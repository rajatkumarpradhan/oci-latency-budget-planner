# oci-latency-budget-planner

Says whether a request can meet its latency target at all, and which hop is spending the budget.

Adding up p95s is not how a request behaves: the tail of one hop does not always meet the tail of the next. This tool fits a distribution to each hop, draws whole requests through them, and reports the end-to-end p50, p95 and p99 against your target, with the share of the average request each hop spends. It reads a CSV of measurements; it does not call a monitoring API.

## What it reports

```
$ python -m lbudget.cli samples/hops.csv --plan samples/plan.json --fail-over
plan checkout-p95: target p95 700.0 ms, 6 hops, 20000 simulated requests
projected p95 740.1 ms   p50 325.0 ms   p99 1115.6 ms   mean 373.8 ms
over budget by 40.1 ms (5.7% over)

HOP                         p50      p95      MEAN   SHARE
----------------------------------------------------------
payments-api               88.0    420.0     138.2   37.0%
search-index               52.0    240.0      80.1   21.5%
catalog-db                 41.0    180.0      61.4   16.4%
auth-service               35.0    120.0      46.3   12.4%
api-gateway                24.0     61.0      28.2    7.5%
edge-tls                   18.0     32.0      19.1    5.1%

  every hop would have to come down by about 5.4% for the target to hold
  the hops that decide it, by share of the average request: payments-api (37%), search-index (21%), catalog-db (16%)
  payments-api alone spends 138.2 ms of the average request, 37% of it
```

Exit codes: `0` inside the target, `2` over it with `--fail-over`, `1` the file could not be read.

## How the model works

Each hop is fitted as a log-normal distribution: the location comes from the median, the spread from the distance between the median and p95 (dividing by 1.6449, the 95th percentile of the standard normal). Latency per hop usually looks like that: a floor, a long right tail, and a mean above the median.

Requests are then drawn hop by hop and summed, 20,000 of them by default. The seed is fixed, so the same file always reports the same numbers and a CI job can compare two runs. The mean contribution of each hop comes from the fit itself, not the draws, so the shares are stable.

A hop with fewer than 30 samples is refused rather than modelled: a p95 from a handful of requests is noise.

## The input

```
name,p50_ms,p95_ms,samples
edge-tls,18,32,12000
payments-api,88,420,7000
```

The plan file sets the target and the simulation:

```json
{"name": "checkout-p95", "target_p95_ms": 700, "draws": 20000, "seed": 7}
```

`--target-ms`, `--draws` and `--seed` override it for a one-off run. A p95 below its own p50, a zero latency, a duplicate hop name or a non-numeric field stops the run with the row number.

## Terraform

`terraform/` creates one OCI health check HTTP monitor per hop, so the numbers the planner reads have somewhere to come from, and reports the probes per hour the set costs:

```
cd terraform
terraform init -backend=false
terraform validate
terraform test
```

`terraform test` runs eight cases against a mocked provider: three monitors at a 60 second interval, a faster interval with a shorter timeout, and six refusals (an interval the service does not offer, a timeout longer than the interval, an empty hop map, a target that is not a URL, a path without a leading slash, a compartment that is not an OCID).

## Deployment status

**Not deployed.** No monitor in `terraform/` has been applied to a tenancy, and CI plans against a mocked provider only, so there are no credentials and no OCI account involved. The hops in `samples/` are invented numbers for a fictional checkout path.

## Limits

- The model assumes the hops are independent. Two hops that share a saturated backend correlate, and then the real p95 is worse than the sum of the fits suggests.
- A log-normal fit from two numbers is a shape, not a measurement. If you have the raw samples, the percentiles you compute from them are better than anything this tool can infer.
- There is no queueing model: a hop that is fast when idle and slow under load is only as good as the window it was measured in.
- The advice is proportional: "every hop down by 5.4%" is arithmetic, not a plan. Which hop to fix is the share column's job, and that is a judgement about what can actually change.
