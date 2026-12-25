resource "aws_cloudwatch_metric_alarm" "scan" {
  alarm_name          = "${local.name}-scan-errors"
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  dimensions          = { FunctionName = aws_lambda_function.scan.function_name }
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 1
  comparison_operator = "GreaterThanOrEqualToThreshold"
  threshold           = 1
  treat_missing_data  = "notBreaching"
}

resource "aws_cloudwatch_event_rule" "scan" {
  name = "${local.name}-scan-errors"
  event_pattern = jsonencode({
    source        = ["aws.cloudwatch"]
    "detail-type" = ["CloudWatch Alarm State Change"]
    resources     = [aws_cloudwatch_metric_alarm.scan.arn]
    detail        = { state = { value = ["ALARM"] } }
  })
}

resource "aws_sqs_queue" "alerts" {
  name                      = "${local.name}-alerts"
  message_retention_seconds = 86400
  sqs_managed_sse_enabled   = true
}

resource "aws_sqs_queue_policy" "alerts" {
  queue_url = aws_sqs_queue.alerts.url
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sqs:SendMessage"
      Resource  = aws_sqs_queue.alerts.arn
      Condition = { ArnEquals = { "aws:SourceArn" = aws_cloudwatch_event_rule.scan.arn } }
    }]
  })
}

resource "aws_cloudwatch_event_target" "alerts" {
  rule       = aws_cloudwatch_event_rule.scan.name
  arn        = aws_sqs_queue.alerts.arn
  depends_on = [aws_sqs_queue_policy.alerts]
}

# Email a person when the alarm fires. Dev omits the address and keeps the SQS record only.
variable "alert_email" {
  type    = string
  default = null
}

locals {
  email_alerts = var.alert_email == null ? 0 : 1
}

resource "aws_sns_topic" "alerts" {
  count = local.email_alerts
  name  = "${local.name}-alerts"
  tags  = local.tags
}

resource "aws_sns_topic_policy" "alerts" {
  count = local.email_alerts
  arn   = aws_sns_topic.alerts[0].arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "events.amazonaws.com" }
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.alerts[0].arn
      Condition = { ArnEquals = { "aws:SourceArn" = aws_cloudwatch_event_rule.scan.arn } }
    }]
  })
}

resource "aws_sns_topic_subscription" "email" {
  count     = local.email_alerts
  topic_arn = aws_sns_topic.alerts[0].arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_event_target" "email" {
  count      = local.email_alerts
  rule       = aws_cloudwatch_event_rule.scan.name
  arn        = aws_sns_topic.alerts[0].arn
  depends_on = [aws_sns_topic_policy.alerts]
}
