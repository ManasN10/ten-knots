output "bucket" {
  value = aws_s3_bucket.data.id
}

output "crossings_job" {
  value = aws_glue_job.crossings.name
}

output "smoke_job" {
  value = aws_glue_job.smoke.name
}
