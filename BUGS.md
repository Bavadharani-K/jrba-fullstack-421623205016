# BUGS.md

## Aadukalam Sports Arena – Bug Fix Record

The following bugs were identified and fixed during development. The fixes were checked using the relevant application tests and manual verification where applicable.

| Bug ID | Bug / Symptom | Root Cause | Fix Applied | Verification |
|---|---|---|---|---|
| T1 | Court slot selection did not use the selected start time correctly. | Frontend sent the start time using the query parameter `start`, while the API expects `start_hour`. | Updated the JavaScript request to send `start_hour`. | Checked the slot request and related application tests. |
| T2 | The booking quote summary did not display the calculated total correctly. | Frontend read `total_amount`, but the quote response field is `total`. | Updated the quote summary code to read `total`. | Checked quote display and JavaScript quote tests. |
| T3 | Peak-hour pricing was not applied correctly for the evening start hour. | Peak-hour condition did not include the configured peak start boundary. | Updated the condition to `hour >= PEAK_FROM`. | Checked pricing test cases around the peak-hour boundary. |
| T4 | A booking ending exactly at closing time was rejected. | Closing-time validation used `>=`, which rejected a booking whose end time equalled the closing hour. | Changed the validation to `start_hour + hours > CLOSE_HOUR`. | Checked the closing-time boundary test. |
| T5 | GST total could be rounded incorrectly. | The calculation did not consistently use nearest-rupee half-up rounding. | Used `(subtotal * GST_PERCENT + 50) // 100` for the GST calculation. | Checked GST rounding test cases. |
| T6 | The default date could differ from the user's Indian calendar date. | The browser's local timezone was used instead of the Asia/Kolkata timezone. | Updated `todayISO` to calculate the date using `Asia/Kolkata`. | Checked the timezone-related JavaScript test. |

## Test Results

- Python test suite: 12 tests passed in the previously recorded run.
- JavaScript quote tests: 4 tests passed in the previously recorded run.
- Integration flow tests: 2 tests passed (`tests/test_flow.py`).
- GitHub Actions workflow was successful for commit `670151c`; the newly added integration test should also be confirmed in the next workflow run after it is pushed.

## Notes

- Keep this file updated if additional bugs are found and fixed.
- The verification descriptions above identify the relevant test area; add exact test names or commit hashes if the assessment requires them and they are available in the repository history.
