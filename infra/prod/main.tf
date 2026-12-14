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
    path = "prod.tfstate"
  }
}

provider "aws" {
  region = "ap-southeast-2"
}

module "audit" {
  source      = "../modules/audit"
  environment = "prod"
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
