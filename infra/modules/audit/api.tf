variable "origin" { type = string }

locals {
  routes = {
    "GET /runs"         = "audit/read"
    "GET /runs/{run}"   = "audit/read"
    "POST /comparisons" = "audit/read"
    "POST /scans"       = "audit/scan"
  }
  api_name = "${local.name}-api"
}

resource "aws_cognito_user_pool" "audit" {
  name = local.name
  admin_create_user_config { allow_admin_create_user_only = true }
  mfa_configuration = "ON"
  software_token_mfa_configuration { enabled = true }
  tags = local.tags
}

resource "aws_cognito_user_group" "operators" {
  name         = "operators"
  user_pool_id = aws_cognito_user_pool.audit.id
}

resource "aws_cognito_resource_server" "audit" {
  identifier   = "audit"
  name         = local.name
  user_pool_id = aws_cognito_user_pool.audit.id
  scope {
    scope_name        = "read"
    scope_description = "Read audit history"
  }
  scope {
    scope_name        = "scan"
    scope_description = "Request a scan"
  }
}

resource "aws_cognito_user_pool_domain" "audit" {
  domain       = "lab-audit-${var.environment}-${substr(sha256(aws_cognito_user_pool.audit.id), 0, 16)}"
  user_pool_id = aws_cognito_user_pool.audit.id
}

resource "aws_cognito_user_pool_client" "browser" {
  name                                 = local.name
  user_pool_id                         = aws_cognito_user_pool.audit.id
  generate_secret                      = false
  supported_identity_providers         = ["COGNITO"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = concat(["openid"], tolist(aws_cognito_resource_server.audit.scope_identifiers))
  callback_urls                        = ["${var.origin}/callback"]
  logout_urls                          = ["${var.origin}/"]
  explicit_auth_flows                  = ["ALLOW_REFRESH_TOKEN_AUTH"]
  prevent_user_existence_errors        = "ENABLED"
}

resource "aws_apigatewayv2_api" "audit" {
  name          = local.name
  protocol_type = "HTTP"
  cors_configuration {
    allow_origins = [var.origin]
    allow_methods = ["GET", "POST"]
    allow_headers = ["authorization", "content-type"]
  }
  tags = local.tags
}

resource "aws_apigatewayv2_authorizer" "audit" {
  api_id           = aws_apigatewayv2_api.audit.id
  name             = local.name
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]
  jwt_configuration {
    audience = [aws_cognito_user_pool_client.browser.id]
    issuer   = "https://${aws_cognito_user_pool.audit.endpoint}"
  }
}

resource "aws_apigatewayv2_integration" "audit" {
  api_id                 = aws_apigatewayv2_api.audit.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 30000
}

resource "aws_apigatewayv2_route" "audit" {
  for_each             = local.routes
  api_id               = aws_apigatewayv2_api.audit.id
  route_key            = each.key
  authorization_type   = "JWT"
  authorization_scopes = [each.value]
  authorizer_id        = aws_apigatewayv2_authorizer.audit.id
  target               = "integrations/${aws_apigatewayv2_integration.audit.id}"
}

resource "aws_apigatewayv2_stage" "audit" {
  api_id      = aws_apigatewayv2_api.audit.id
  name        = "$default"
  auto_deploy = true
  default_route_settings {
    throttling_burst_limit = 5
    throttling_rate_limit  = 2
  }
}

resource "aws_lambda_permission" "gateway" {
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.audit.execution_arn}/*/*"
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.api_name}"
  retention_in_days = 7
  tags              = local.tags
}

resource "aws_iam_role" "api" {
  name               = local.api_name
  assume_role_policy = aws_iam_role.scan.assume_role_policy
  tags               = local.tags
}

resource "aws_iam_role_policy" "api" {
  role = aws_iam_role.api.id
  name = local.api_name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["dynamodb:GetItem", "dynamodb:Query"], Resource = aws_dynamodb_table.history.arn },
      { Effect = "Allow", Action = "lambda:InvokeFunction", Resource = aws_lambda_function.scan.arn },
      { Effect = "Allow", Action = ["logs:CreateLogStream", "logs:PutLogEvents"], Resource = "${aws_cloudwatch_log_group.api.arn}:*" }
    ]
  })
}

resource "aws_lambda_function" "api" {
  function_name    = local.api_name
  role             = aws_iam_role.api.arn
  handler          = "aws_lab_audit.api.lambda_handler"
  runtime          = "python3.13"
  memory_size      = 256
  timeout          = 29
  filename         = data.archive_file.scan.output_path
  source_code_hash = data.archive_file.scan.output_base64sha256
  environment {
    variables = {
      AUDIT_REGION  = "ap-southeast-2"
      AUDIT_PROJECT = var.project
      AUDIT_TABLE   = aws_dynamodb_table.history.name
      SCAN_FUNCTION = aws_lambda_function.scan.function_name
    }
  }
  tags       = local.tags
  depends_on = [aws_iam_role_policy.api]
}

output "endpoint" { value = aws_apigatewayv2_api.audit.api_endpoint }
output "functions" { value = [aws_lambda_function.api.arn, aws_lambda_function.scan.arn] }
