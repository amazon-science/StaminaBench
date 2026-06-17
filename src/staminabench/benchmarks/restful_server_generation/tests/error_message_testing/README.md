# Error Message Testing

This directory contains tools for comprehensive testing of error messages in generated test suites.

## Overview

The error message testing script:
1. Generates a comprehensive test suite that exercises all TestSpec classes
2. Performs static analysis to extract all assertion error messages from generated code
3. Runs tests against a mock failing server to verify messages work at runtime
4. Checks for unformatted variable strings (like `{response.content}`)
5. Saves all messages to a file for review

## Files

- **test_error_messages.py** - Main testing script
- **mock_failing_server.py** - Mock FastAPI server that deliberately fails for testing
- **README.md** - This file

## Usage

From the project root:

```bash
uv run python benchmarks/restful_server_generation/tests/error_message_testing/test_error_messages.py
```

The script will:
1. **Phase 1:** Generate a comprehensive schema with 4 entities, 6 analytics operations, and various constraints
2. **Phase 2:** Analyze the generated test code statically to extract all error messages
3. **Phase 3:** Run the tests against a mock failing server to collect runtime error messages
4. **Phase 3.5:** Generate and test change-based TestSpecs by simulating schema changes (NEW!)
5. **Phase 4:** Save all results to `all_error_messages.txt`
6. **Phase 5:** Display final summary report

## Output

The script produces `all_error_messages.txt` with:
- **Summary** - Coverage statistics and issue counts
- **TestSpec Coverage** - Which TestSpec classes were exercised
- **Static Issues** - Unformatted variables found in source code
- **Runtime Issues** - Unformatted variables found in test output
- **Static Analysis Messages** - All assertion error messages extracted from code
- **Runtime Output Messages** - All error messages from actual test execution
- **Full Test Output** - Complete output from test run

## Expected Coverage

The script aims to exercise the TestSpec classes defined in
`schema_gen/ir/test_model.py`. As of writing those are:

### Base schema TestSpecs
- **CRUDTestSpec** — Create/Read/Update/Delete on each entity
- **BulkTestSpec** — bulk create/read/delete
- **AnalyticsEndpointTestSpec** — sum/count/min/max/avg endpoints
- **ValidationTestSpec** — min/max, length, type, required, nullable
- **ReferenceIntegrityTestSpec** — references and cascading deletes
- **RelationshipTestSpec** — entity relationships

### Action TestSpecs (state transitions on enum fields)
- **ActionHappyPathTestSpec** — successful transition + effect assertions
- **ActionWrongStatusTestSpec** — 409 when called from a wrong from-state
- **ActionGuardFailureTestSpec** — 400 when a guard condition fails
- **ActionNotFoundTestSpec** — 404 on a missing entity

### Change-based TestSpecs (exist/deleted assertions per turn)
- **TestEntityExists / TestEntityDeleted**
- **TestFieldExists / TestFieldDeleted**
- **TestAnalyticsEndpointExists / TestAnalyticsEndpointDeleted**

## Verification Criteria

The script checks for:

1. **Coverage**: All applicable TestSpec classes generate at least one test
2. **Static Analysis**: All assertion lines with error messages are found
3. **Formatting**: No unformatted variables like `{response.content}` in f-strings
4. **Runtime**: All error messages work correctly when tests actually fail
5. **Truncation**: Large response content is properly truncated to 200 characters

## Mock Server

The mock failing server (`mock_failing_server.py`) deliberately:
- Returns 404 for GET requests (triggers "expected 200" errors)
- Returns 500 for POST requests (triggers creation failure errors)
- Returns 422 for PATCH requests (triggers validation errors)
- Returns 403 for DELETE requests (triggers deletion failure errors)
- Returns wrong types for analytics endpoints (strings instead of numbers)
- Returns large content to test truncation logic

## Common Issues

### Unformatted Variables
If you see issues like:
```
Found unformatted variable 'response.content' in output: ...
```

This means a string literal contains `{response.content}` but is not an f-string, so the variable won't be formatted. Fix by:
- Adding `f` prefix: `f"Message {var}"`
- Or using double braces for literal: `"Message {{var}}"`

### Missing Coverage
If TestSpec classes show as "NOT COVERED", check:
1. Is it a change-based TestSpec? (Expected to not be covered)
2. Does the schema actually trigger this test type?
3. Are the indicators in `count_testspec_coverage()` correct?

## How Phase 3.5 Works (Change-Based Tests)

Phase 3.5 automatically tests change-based TestSpecs by:

1. **Creating a modified schema** - Takes the base schema and simulates changes:
   - Adds a new entity (`NewTestEntity`)
   - Removes an entity (`OldTestEntity`)
   - Adds a field (`new_test_field`) to an existing entity
   - Removes a field (`removed_field`) from an existing entity
   - Adds an analytics endpoint
   - Removes an analytics endpoint

2. **Generating ChangePlans** - Creates ChangePlan objects tracking what changed

3. **Calling `generate_tests_from_affected_artifacts()`** - Generates test specs for the changes

4. **Running the tests** - Executes the change tests against the mock server

This ensures **complete coverage** of all 12 TestSpec classes without requiring manual schema modification.

## Exit Codes

- **0** - Success (all covered TestSpecs passed, no formatting issues)
- **1** - Failure (coverage gaps or formatting issues found)

Note: Change-based TestSpecs not being covered is expected and does not cause failure.
