# EmbedTwin AI - Iteration 3 Plan

## Objective
Transform a G1-approved behavioral model into a verified and reproducible simulation package by implementing two specialized agents (Simulation Software Engineer and Verification & Release Engineer) with G2/G3 approval gates, verification framework, deterministic testing, release management, and a local dashboard.

## Repository State (Iteration 1 & 2 Status)

### Working Location
- Root: `/run/media/yacine/yassine/EmbedTwin-AI-/`
- Source: `src/embetwin/`
- Tests: `tests/` (62 tests passing)
- Git root: `/run/media/yacine/yassine/EmbedTwin-AI-/`

### Existing Infrastructure (Iteration 1)
- **Behavioral IR**: Pydantic models (SystemModel, InputSignal, OutputSignal, InternalVariable, State, Transition, Timer, EventModel)
- **Expression Engine**: Safe AST-based interpreter (no eval/exec)
- **Simulation Engine**: Deterministic discrete-event simulation with priority queue scheduler
- **CLI**: list-devices, validate, simulate, test, export
- **Device Models**: thermal_controller, sensor_interface with YAML + reference.py oracles
- **TraceRecorder**: JSON trace recording and export

### Test Results (Iteration 1)
- 45 unit tests: PASS
- 3 integration tests: PASS
- 7 property-based tests: PASS
- 7 security tests: PASS
- **Total: 62/62 PASS**

## Implementation Phases

### Phase 1 — Foundation Audit (Days 1-2)
- [ ] Create `docs/` directory structure
- [ ] Run all Iteration 1 tests (62 tests) - confirm they pass
- [ ] Inspect G1 approval and artifact formats (none exist yet - need test fixtures)
- [ ] Create `docs/ITERATION_3_PLAN.md`

**Dependencies**: None (fresh start)
**Risks**: No G1 approval records exist; test fixtures needed
**Acceptance**: Plan document created, baseline tests confirmed passing

### Phase 2 — Simulation Engineering Agent (Days 3-6)
**File**: `src/embetwin/agents/simulation_engineer.py`

**Responsibilities**:
- A: Approval and model integrity checks (G1 verification, SHA-256)
- B: Simulation compatibility analysis (COMPATIBLE / COMPATIBLE_WITH_WARNINGS / INCOMPATIBLE / REQUIRES_USER_DECISION)
- C: Simulation configuration generation (typed SimulationConfiguration)
- D: IR compilation using existing engine
- E: Simulation execution (single/multiple scenarios, timed sequences, boundary tests)

**Required Outputs**:
- `SimulationCompatibilityReport`
- `SimulationConfiguration`
- `CompiledSimulation`
- `SimulationExecutionResult`
- `SimulationTrace`
- `SimulationExecutionManifest`

**Dependencies**: Iteration 1 simulation engine, models, expression engine
**Risks**: No G1 approval infrastructure exists yet
**Acceptance**: Agent loads G1-approved model, verifies integrity, analyzes compatibility, generates config, executes deterministically

### Phase 3 — Verification Schemas (Days 7-8)
**Directory**: `src/embetwin/verification/`

**Schemas**:
- `TestScenario`: scenario_id, name, description, model_id, initial_inputs, input_events, simulation_duration, expected_assertions, oracle_type, priority
- `ExpectedAssertion`: assertion_id, target, expected_condition, tolerance, evidence_refs, oracle_classification, criticality
- `VerificationPlan`: plan_id, model_id, requirements, scenarios
- `OracleType`: REQUIREMENT_ORACLE, REFERENCE_MODEL, APPROVED_TRACE, PROPERTY_ORACLE, METAMORPHIC_ORACLE, OBSERVATIONAL_ONLY

**Dependencies**: Existing Pydantic models
**Risks**: Schema complexity
**Acceptance**: All schemas defined, serializable, typed

### Phase 4 — Scenario Generation (Days 9-11)
**Categories**: Nominal, Boundary, State-machine, Temporal, Input validation, Error/recovery, Long-sequence, Property-based

**Dependencies**: Phase 3 schemas
**Risks**: Generating meaningless scenarios
**Acceptance**: All scenario categories generate valid, deterministic scenarios

### Phase 5 — Verification Engine (Days 12-15)
**Components**:
- Independent oracle execution (no reuse of simulator transition logic)
- Trace comparison
- Assertion engine with temporal assertions
- Failure classification
- Coverage metrics calculation
- Verification report generation

**Oracle classifications**: REQUIREMENT_ORACLE, REFERENCE_MODEL, APPROVED_TRACE, PROPERTY_ORACLE, METAMORPHIC_ORACLE, OBSERVATIONAL_ONLY

**Test result statuses**: PASS, FAIL, INCONCLUSIVE, NOT_RUN, BLOCKED

**Dependencies**: Phase 3-4
**Risks**: Circular dependency (simulator as its own oracle)
**Acceptance**: Independent verification works, failures classified correctly, coverage calculated accurately

### Phase 6 — Diagnosis and Bounded Repair (Days 16-17)
**Components**:
- Diagnosis report generation
- Bounded repair (max 2 attempts)
- Semantic change prevention
- Regression execution

**Strict boundaries**: AI may only correct non-semantic configuration/scenario issues. Semantic model changes require G1 reapproval.

**Dependencies**: Phase 5
**Risks**: Infinite repair loops
**Acceptance**: Bounded repair works, semantic changes blocked, regression runs

### Phase 7 — G2 and G3 Approval Gates (Days 18-20)
**G2**: Candidate Validation Approval - bound to model hash, config hash, plan hash, test suite hash, verification report hash

**G3**: Final Release Approval - bound to release-manifest hash

**CLI commands**:
- `embedtwin validation review <run-id>`
- `embedtwin validation approve <run-id> --sha256 <hash>`
- `embedtwin validation reject <run-id> --reason "..."`
- `embedtwin release prepare <run-id>`
- `embedtwin release approve <release-id> --sha256 <hash>`
- `embedtwin release reject <release-id> --reason "..."`

**Dependencies**: Phase 5-6
**Risks**: Approval bypass
**Acceptance**: No automatic approval, hash-bound approvals work, G2 required before G3

### Phase 8 — Dashboard (Days 21-22)
**Stack**: FastAPI, Jinja2, Vanilla JS, HTML/CSS
**Location**: `src/embetwin/web/`

**Pages**: Overview, Model inspection, Simulation inspection, Verification inspection, Release inspection

**Security**: Bind to 127.0.0.1, no public exposure, no shell endpoints, no CORS permissiveness

**CLI**: `embedtwin dashboard`

**Dependencies**: Phase 5-7
**Risks**: Path traversal, unauthorized file access
**Acceptance**: Dashboard starts locally, pages render, security controls enforced

### Phase 9 — End-to-End Validation (Days 23-25)
- Complete synthetic workflow using thermal_controller test fixture
- All automated tests pass
- Regression behavior verified
- Release reproducibility verified
- Documentation complete

**Dependencies**: All phases
**Risks**: No real G1 approval exists
**Acceptance**: Complete workflow demonstrated with labeled test fixture

## Documentation Files

| File | Purpose |
|------|---------|
| docs/ITERATION_3_PLAN.md | This plan |
| docs/ARCHITECTURE.md | Updated with Iteration 3 architecture |
| docs/ITERATION_3.md | Final report |
| docs/SIMULATION_ENGINEERING.md | Agent 3 architecture |
| docs/VERIFICATION_METHODOLOGY.md | Agent 4 architecture |
| docs/TEST_ORACLES.md | Oracle design |
| docs/COVERAGE_METRICS.md | Coverage methodology |
| docs/APPROVAL_WORKFLOW.md | G1/G2/G3 workflow |
| docs/RELEASE_MANAGEMENT.md | Release packaging |
| docs/DASHBOARD.md | Dashboard usage |
| docs/SECURITY.md | Security controls |

## New CLI Commands

```
embedtwin simulation compatibility <system-id>
embedtwin simulation configure <system-id>
embedtwin simulation run <system-id> --scenario <file>
embedtwin simulation run <system-id> --suite <suite-file>
embedtwin verify plan <system-id>
embedtwin verify generate <system-id>
embedtwin verify run <system-id>
embedtwin verify run <system-id> --suite <suite-file>
embedtwin verify report <run-id>
embedtwin verify coverage <run-id>
embedtwin verify diagnose <run-id>
embedtwin validation review <run-id>
embedtwin validation approve <run-id> --sha256 <hash>
embedtwin validation reject <run-id> --reason "..."
embedtwin release prepare <run-id>
embedtwin release list
embedtwin release show <release-id>
embedtwin release review <release-id>
embedtwin release approve <release-id> --sha256 <hash>
embedtwin release reject <release-id> --reason "..."
embedtwin dashboard
```

## New File Structure

```
src/embetwin/
  agents/
    __init__.py
    simulation_engineer.py    # Agent 3
    verification_engineer.py  # Agent 4
  verification/
    __init__.py
    planner.py
    scenario_generator.py
    scenario_models.py
    oracle_registry.py
    oracle_base.py
    reference_runner.py
    assertion_engine.py
    comparison.py
    coverage.py
    diagnostics.py
    report_generator.py
    regression.py
  orchestration/
    __init__.py
    simulation_workflow.py
    verification_workflow.py
    release_workflow.py
    state.py
    nodes.py
    checkpoints.py
  web/
    __init__.py
    app.py
    routes.py
    services.py
    templates/
    static/
```

## Acceptance Criteria (Definition of Done)

1. Iteration 1 tests (62) still pass
2. Iteration 2 tests still pass (if any exist)
3. G1-approved models can be loaded and integrity-checked
4. Unapproved/modified models rejected
5. Simulation compatibility analysis works
6. Simulation configurations validated
7. IR compiled and executed deterministically
8. Traces reproducible
9. Verification plans generated
10. Test scenarios generated and validated
11. Independent oracles work
12. Expected vs actual compared
13. Failures classified correctly
14. Coverage metrics calculated accurately
15. Inconclusive behavior reported honestly
16. Diagnosis bounded (max 2 attempts)
17. Semantic model changes require G1 reapproval
18. G2 approval explicit and hash-bound
19. Release preparation checks all artifacts
20. G3 approval explicit and hash-bound
21. Only G3-approved releases marked released
22. Released packages inspectable/executable
23. Dashboard works locally
24. Security tests pass
25. Complete synthetic workflow executes
26. Documentation complete
27. Actual results reported (no fabricated metrics)

## Risks and Mitigations

| Risk | Mitigation |
|------|------------|
| No G1 approval records exist | Create labeled test fixtures clearly marked as synthetic |
| No Iteration 2 artifacts | Skip Iteration 2 dependencies, work from Iteration 1 baseline |
| Circular dependency (simulator as oracle) | Use device reference implementations as independent oracles |
| Infinite repair loops | Max 2 repair attempts, then stop and request human review |
| Approval bypass | All approvals hash-bound, no automatic inference |
| Dashboard security | Bind to 127.0.0.1, path traversal protection, no shell endpoints |