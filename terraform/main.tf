terraform {
  required_version = ">= 1.9.0"
  required_providers {
    oci = {
      source  = "oracle/oci"
      version = ">= 6.0.0"
    }
  }
}

provider "oci" {
  tenancy_ocid = var.tenancy_ocid
  region       = var.region
}

variable "tenancy_ocid" {
  description = "Tenancy OCID. Only needed for a real plan or apply."
  type        = string

  validation {
    condition     = startswith(var.tenancy_ocid, "ocid1.tenancy.")
    error_message = "the tenancy OCID must start with ocid1.tenancy."
  }
}

variable "region" {
  description = "Region identifier, for example ap-mumbai-1."
  type        = string
}

variable "compartment_id" {
  description = "Compartment that owns the monitors."
  type        = string

  validation {
    condition     = startswith(var.compartment_id, "ocid1.")
    error_message = "the compartment id must look like an OCID."
  }
}

variable "interval_seconds" {
  description = "How often each monitor probes, in seconds."
  type        = number
  default     = 60

  validation {
    condition     = contains([10, 30, 60, 120, 300, 600, 1800], var.interval_seconds)
    error_message = "the health check service accepts 10, 30, 60, 120, 300, 600 or 1800 seconds."
  }
}

variable "timeout_seconds" {
  description = "How long a probe may take before it counts as a failure."
  type        = number
  default     = 10

  validation {
    condition     = var.timeout_seconds > 0 && var.timeout_seconds < var.interval_seconds
    error_message = "the timeout must be positive and shorter than the interval."
  }
}

variable "hops" {
  description = "One monitor per hop, keyed by hop name: the URL each probe fetches."
  type = map(object({
    target = string
    path   = string
  }))

  validation {
    condition     = length(var.hops) > 0 && length(var.hops) <= 20
    error_message = "give between one and twenty hops."
  }

  validation {
    condition     = alltrue([for hop in values(var.hops) : startswith(hop.target, "http")])
    error_message = "every target must be an http or https URL."
  }

  validation {
    condition     = alltrue([for hop in values(var.hops) : startswith(hop.path, "/")])
    error_message = "every path must start with a slash."
  }
}

# One monitor per hop. The planner reads what these record; a hop with no
# monitor is a hop whose latency nobody can put a number on.
resource "oci_health_checks_http_monitor" "hop" {
  for_each = var.hops

  compartment_id      = var.compartment_id
  display_name        = each.key
  protocol            = "HTTPS"
  method              = "GET"
  path                = each.value.path
  port                = 443
  interval_in_seconds = var.interval_seconds
  timeout_in_seconds  = var.timeout_seconds
  is_enabled          = true
  targets             = [each.value.target]

  freeform_tags = {
    managed_by = "latency-budget-planner"
  }
}

output "monitor_ids" {
  description = "Monitor OCIDs keyed by hop name."
  value       = { for name, monitor in oci_health_checks_http_monitor.hop : name => monitor.id }
}

output "monitor_count" {
  description = "How many monitors the plan creates."
  value       = length(var.hops)
}

output "interval_seconds" {
  description = "Probe interval every monitor uses."
  value       = var.interval_seconds
}

output "probes_per_hour" {
  description = "Probes per hour across all hops, which is what the health check bill is based on."
  value       = length(var.hops) * (3600 / var.interval_seconds)
}
