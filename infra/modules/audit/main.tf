variable "environment" {
  type = string
}
variable "project" {
  type = string
}

locals {
  name = "aws-lab-audit-${var.environment}"
  tags = { Environment = var.environment, ManagedBy = "Terraform" }
  # Dev is torn down daily, so only prod keeps restorable, undeletable history.
  protected = var.environment == "prod"
}

resource "aws_dynamodb_table" "history" {
  name         = "${local.name}-history"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "scope"
  range_key    = "run"
  attribute {
    name = "scope"
    type = "S"
  }
  attribute {
    name = "run"
    type = "S"
  }
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
  point_in_time_recovery {
    enabled = local.protected
  }
  deletion_protection_enabled = local.protected
  tags                        = local.tags
}

resource "aws_cloudwatch_log_group" "scan" {
  name              = "/aws/lambda/${local.name}"
  retention_in_days = 7
  tags              = local.tags
}

resource "aws_iam_role" "scan" {
  name = "${local.name}-scan"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
  tags = local.tags
}

resource "aws_iam_role_policy" "scan" {
  name = "${local.name}-access"
  role = aws_iam_role.scan.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "ReadRegionalInventory"
        Effect    = "Allow"
        Action    = ["ec2:DescribeVolumes", "ec2:DescribeAddresses", "ec2:DescribeNatGateways", "ec2:DescribeSnapshots", "ec2:DescribeImages"]
        Resource  = "*"
        Condition = { StringEquals = { "aws:RequestedRegion" = "ap-southeast-2" } }
      },
      {
        Sid      = "WriteOwnHistory"
        Effect   = "Allow"
        Action   = ["dynamodb:PutItem"]
        Resource = aws_dynamodb_table.history.arn
      },
      {
        Sid      = "WriteOwnLogs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.scan.arn}:*"
      }
    ]
  })
}

data "archive_file" "scan" {
  type        = "zip"
  output_path = "${path.root}/${local.name}.zip"
  source {
    filename = "aws_lab_audit/api.py"
    content  = file("${path.module}/../../../src/aws_lab_audit/api.py")
  }
  source {
    filename = "aws_lab_audit/__init__.py"
    content  = file("${path.module}/../../../src/aws_lab_audit/__init__.py")
  }
  source {
    filename = "aws_lab_audit/audit.py"
    content  = file("${path.module}/../../../src/aws_lab_audit/audit.py")
  }
  source {
    filename = "aws_lab_audit/history.py"
    content  = file("${path.module}/../../../src/aws_lab_audit/history.py")
  }
  source {
    filename = "aws_lab_audit/handler.py"
    content  = file("${path.module}/../../../src/aws_lab_audit/handler.py")
  }
}

resource "aws_lambda_function" "scan" {
  function_name    = local.name
  role             = aws_iam_role.scan.arn
  handler          = "aws_lab_audit.handler.lambda_handler"
  runtime          = "python3.13"
  architectures    = ["x86_64"]
  memory_size      = 256
  timeout          = 30
  filename         = data.archive_file.scan.output_path
  source_code_hash = data.archive_file.scan.output_base64sha256
  environment {
    variables = {
      AUDIT_REGION  = "ap-southeast-2"
      AUDIT_PROJECT = var.project
      AUDIT_TABLE   = aws_dynamodb_table.history.name
    }
  }
  tags       = local.tags
  depends_on = [aws_iam_role_policy.scan]
}
