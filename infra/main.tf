# Only four things: a private bucket, a role Glue can use on that bucket, one Glue job, one budget.

resource "aws_s3_bucket" "data" {
  bucket = var.bucket_name
}

resource "aws_s3_bucket_public_access_block" "data" {
  bucket                  = aws_s3_bucket.data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "data" {
  bucket = aws_s3_bucket.data.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_ownership_controls" "data" {
  bucket = aws_s3_bucket.data.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# Raw uploads and benchmark copies are deleted after 14 days.
resource "aws_s3_bucket_lifecycle_configuration" "data" {
  bucket = aws_s3_bucket.data.id
  rule {
    id     = "expire-raw"
    status = "Enabled"
    filter {
      prefix = "raw/"
    }
    expiration {
      days = 14
    }
  }
  rule {
    id     = "expire-bench"
    status = "Enabled"
    filter {
      prefix = "bench/"
    }
    expiration {
      days = 14
    }
  }
}

data "aws_iam_policy_document" "glue_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["glue.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "glue" {
  name               = "ten-knots-glue"
  assume_role_policy = data.aws_iam_policy_document.glue_assume.json
}

# Read and write this bucket, and write logs. Nothing else.
data "aws_iam_policy_document" "glue_access" {
  statement {
    sid       = "ListBucket"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation"]
    resources = [aws_s3_bucket.data.arn]
  }
  statement {
    sid       = "ReadWriteObjects"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.data.arn}/*"]
  }
  statement {
    sid       = "WriteLogs"
    actions   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["arn:aws:logs:*:*:log-group:/aws-glue/*"]
  }
}

resource "aws_iam_role_policy" "glue" {
  name   = "ten-knots-glue-bucket-and-logs"
  role   = aws_iam_role.glue.id
  policy = data.aws_iam_policy_document.glue_access.json
}

resource "aws_s3_object" "crossings_sql" {
  bucket = aws_s3_bucket.data.id
  key    = "code/crossings.sql"
  source = "${path.module}/../sql/crossings.sql"
  etag   = filemd5("${path.module}/../sql/crossings.sql")
}

resource "aws_s3_object" "zones_csv" {
  bucket = aws_s3_bucket.data.id
  key    = "code/zones.csv"
  source = "${path.module}/../data_ref/zones.csv"
  etag   = filemd5("${path.module}/../data_ref/zones.csv")
}

# Built by `make package` from the tenknots folder.
resource "aws_s3_object" "package" {
  bucket = aws_s3_bucket.data.id
  key    = "code/tenknots.zip"
  source = "${path.module}/../dist/tenknots.zip"
  etag   = filemd5("${path.module}/../dist/tenknots.zip")
}

resource "aws_s3_object" "glue_script" {
  bucket = aws_s3_bucket.data.id
  key    = "code/glue_crossings.py"
  source = "${path.module}/glue/glue_crossings.py"
  etag   = filemd5("${path.module}/glue/glue_crossings.py")
}

resource "aws_s3_object" "smoke_script" {
  bucket = aws_s3_bucket.data.id
  key    = "code/glue_smoke.py"
  source = "${path.module}/glue/glue_smoke.py"
  etag   = filemd5("${path.module}/glue/glue_smoke.py")
}

locals {
  glue_common = {
    "--job-language"                     = "python"
    "--enable-spark-ui"                  = "true"
    "--spark-event-logs-path"            = "s3://${aws_s3_bucket.data.id}/sparkui/"
    "--enable-continuous-cloudwatch-log" = "true"
    "--conf"                             = "spark.sql.session.timeZone=UTC"
  }
}

resource "aws_glue_job" "crossings" {
  name              = "ten-knots-crossings"
  role_arn          = aws_iam_role.glue.arn
  glue_version      = "6.0"
  worker_type       = "G.1X"
  number_of_workers = var.max_workers
  timeout           = 60
  max_retries       = 0
  execution_class   = var.execution_class

  execution_property {
    max_concurrent_runs = 1
  }

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${aws_s3_bucket.data.id}/${aws_s3_object.glue_script.key}"
  }

  default_arguments = merge(local.glue_common, {
    "--extra-files"     = "s3://${aws_s3_bucket.data.id}/${aws_s3_object.crossings_sql.key},s3://${aws_s3_bucket.data.id}/${aws_s3_object.zones_csv.key}"
    "--extra-py-files"  = "s3://${aws_s3_bucket.data.id}/${aws_s3_object.package.key}"
    "--bucket"          = aws_s3_bucket.data.id
    "--start"           = "2025-10-01"
    "--end"             = "2026-05-31"
    "--zones"           = "CHES,NYNJ,DELB,MORE"
    "--include_rule_on" = "false"
    "--variant"         = "main"
  })
}

# Two-minute check: reads one file and writes one.
resource "aws_glue_job" "smoke" {
  name              = "ten-knots-smoke"
  role_arn          = aws_iam_role.glue.arn
  glue_version      = "6.0"
  worker_type       = "G.1X"
  number_of_workers = 2
  timeout           = 10
  max_retries       = 0
  execution_class   = var.execution_class

  execution_property {
    max_concurrent_runs = 1
  }

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${aws_s3_bucket.data.id}/${aws_s3_object.smoke_script.key}"
  }

  default_arguments = merge(local.glue_common, { "--bucket" = aws_s3_bucket.data.id })
}

resource "aws_budgets_budget" "monthly" {
  name         = "ten-knots"
  budget_type  = "COST"
  limit_amount = "25"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = [5, 15, 25]
    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value
      threshold_type             = "ABSOLUTE_VALUE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.alert_email]
    }
  }
}
