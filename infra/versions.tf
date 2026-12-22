terraform {
  required_version = ">= 1.9"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
  # State stays on this computer and out of git (see .gitignore).
  backend "local" {
    path = "terraform.tfstate"
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { project = "ten-knots" }
  }
}
