SUPPLYSOLVER ACADEMY — ISOLATED TRAINING CASE
Case version: 1.0
Documentation updated: 2026-12-10

Files
- training-baseline.json: canonical eight-week solver scenario.
- training-alternative.json: separate promotion/additional-labor assumptions.
- training-results.json: actual measured optimize() results, timestamp and deltas.
- supplier-lead-times.csv: reference-only order lead times, NOT enforced by the purchase model.
- training_case.py: deterministic generator and real-solver reproduction script.

Planner workflow (no programming required)
1. Open Help > End-to-end consumer goods case.
2. Select the explicit training-isolation checkbox.
3. Choose Create isolated training baseline. A NEW owned scenario is created;
   the current dataset/context is not changed and optimization is not started.
4. Open Active Scenarios, find the created training name/ID and Select it.
5. Open Planning Studio > Manual. Confirm eight weeks, TRAIN_ identifiers
   and balanced policy; validate and deliberately run the solver.
6. Review actual completed/infeasible status and keep the executed baseline.
7. Create the isolated training alternative, Select it in Active Scenarios,
   review its two input changes, validate and run.
8. Select the actual baseline and alternative plans in Scenario Comparison.
   Matching entity sets/horizon permit comparison, but demand/labor assumptions differ.
9. Prepare the decision brief; do not approve or publish operational orders from training data.

Existing constraints still apply. If mandatory global rules are incompatible
with TRAIN_ identifiers, ask for an administrator-approved isolated training
account/workspace. Do not disable or bypass mandatory rules to force a result.

The alternative increases TRAIN_SKU_01 demand by 30% in all five markets in
weeks 3-6, and adds 200 available labor hours per week to TRAIN_PLANT_C for
those same weeks. All other physical inputs remain the same. No original file,
workspace, user registry, approved plan or operational dataset is overwritten.

Measured reference (balanced, actual existing HiGHS MILP engine)
Baseline:    fill rate 92.91%; shortage 1,530.0 cases; physical cost EUR 72,493.14.
Alternative: fill rate 95.94%; shortage   881.8 cases; physical cost EUR 76,076.14.
Alternative serves 800 more cases while demand rises by 151.8 cases.
Fill-rate delta is +3.03 percentage points. Physical-cost delta is +EUR 3,583.00.

Model boundaries
- Plant, line-option and lane quantity bounds are per SKU/week; labor is shared.
- Six named lines exist, but no detailed line-wide shared capacity/sequence is modeled.
- Supplier source capacity, aggregate supplier/material capacity, MOQ and raw stock
  balance are enforced. Receipts occur in their modeled purchase period.
- Supplier ORDER lead times in the reference CSV are NOT purchase-to-receipt constraints.
- South plant-to-DC inbound transportation has one-week lead time; this IS enforced.
- Original terminal safety stock, aggregate DC volume and market fill minima are hard.
- Added labor is a hypothetical new input; its overtime premium is not separately priced.
- No batch expiry/FEFO, allergens, separate packaging-line scheduling, inventory valuation,
  order-level OTIF or automatic food-safety approval.
- All entities, prices and demands are synthetic and not company operational data.

Optional technical reproduction
From repository root, with the existing backend requirements installed:
  python backend/static/help/samples/training_case.py

The script writes ONLY the fixed Help sample files beside itself. It calls
the existing optimizer and does not use AI, external networks or an alternative
optimization engine. It does not initialize accounts or mutate planning storage.
After changing case inputs or mathematical code, rerun it and update the
measured case-study table. Runtime and alternative equivalent allocations may
vary by platform/solver version; the evidence is not a performance guarantee.

The generic CSV staging gateway does not import these canonical JSON files
as a complete planning network. Use the explicit Help training action, which
calls the existing owner-scoped scenario service with a separate baseline.
