terraform {
  required_version = ">= 1.9, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
  }
  backend "local" {
    path = "dev.tfstate"
  }
}

provider "aws" {
  allowed_account_ids = [var.account_id]
  region              = "ap-southeast-2"
}

module "audit" {
  origin      = "http://localhost:5173"
  source      = "../modules/audit"
  environment = "dev"
  project     = var.project
}

variable "project" {
  type     = string
  nullable = false
  validation {
    condition     = length(trimspace(var.project)) > 0
    error_message = "Project must not be empty."
  }
}
