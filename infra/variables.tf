variable "region" {
  description = "AWS region for every resource."
  type        = string
  default     = "us-east-1"
}

variable "bucket_name" {
  description = "Globally unique S3 bucket name, for example ten-knots-<your initials>-<random digits>."
  type        = string
}

variable "alert_email" {
  description = "Where budget alerts go. Set it in terraform.tfvars, which git ignores."
  type        = string
}

variable "execution_class" {
  description = "FLEX (cheaper, may wait or fail to start) or STANDARD."
  type        = string
  default     = "FLEX"
  validation {
    condition     = contains(["FLEX", "STANDARD"], var.execution_class)
    error_message = "execution_class must be FLEX or STANDARD."
  }
}

variable "max_workers" {
  description = "Glue workers. Never above 10; lower it if the account's DPU quota is smaller."
  type        = number
  default     = 10
  validation {
    condition     = var.max_workers >= 2 && var.max_workers <= 10
    error_message = "max_workers must be between 2 and 10."
  }
}
