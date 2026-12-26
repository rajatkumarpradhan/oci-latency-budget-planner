# The provider is mocked, so the plan runs without credentials or a tenancy.
mock_provider "oci" {}

variables {
  tenancy_ocid   = "ocid1.tenancy.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  region         = "ap-mumbai-1"
  compartment_id = "ocid1.compartment.oc1..aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  hops = {
    edge-tls     = { target = "https://edge.example.com", path = "/healthz" }
    api-gateway  = { target = "https://api.example.com", path = "/healthz" }
    payments-api = { target = "https://pay.example.com", path = "/healthz" }
  }
}

run "plans_one_monitor_per_hop" {
  command = plan

  assert {
    condition     = output.monitor_count == 3
    error_message = "three hops mean three monitors."
  }

  assert {
    condition     = output.probes_per_hour == 180
    error_message = "three monitors every 60 seconds is 180 probes an hour."
  }

  assert {
    condition     = oci_health_checks_http_monitor.hop["payments-api"].protocol == "HTTPS"
    error_message = "the monitors probe over HTTPS."
  }
}

run "a_faster_interval_raises_the_probe_count" {
  command = plan

  variables {
    interval_seconds = 30
    timeout_seconds  = 5
  }

  assert {
    condition     = output.probes_per_hour == 360
    error_message = "halving the interval doubles the probes."
  }

  assert {
    condition     = output.interval_seconds == 30
    error_message = "the output reports the interval in force."
  }
}

run "rejects_an_interval_the_service_does_not_offer" {
  command = plan

  variables {
    interval_seconds = 45
  }

  expect_failures = [var.interval_seconds]
}

run "rejects_a_timeout_longer_than_the_interval" {
  command = plan

  variables {
    interval_seconds = 10
    timeout_seconds  = 30
  }

  expect_failures = [var.timeout_seconds]
}

run "rejects_an_empty_hop_map" {
  command = plan

  variables {
    hops = {}
  }

  expect_failures = [var.hops]
}

run "rejects_a_target_that_is_not_a_url" {
  command = plan

  variables {
    hops = { edge = { target = "edge.example.com", path = "/healthz" } }
  }

  expect_failures = [var.hops]
}

run "rejects_a_path_without_a_leading_slash" {
  command = plan

  variables {
    hops = { edge = { target = "https://edge.example.com", path = "healthz" } }
  }

  expect_failures = [var.hops]
}

run "rejects_a_compartment_that_is_not_an_ocid" {
  command = plan

  variables {
    compartment_id = "observability"
  }

  expect_failures = [var.compartment_id]
}
