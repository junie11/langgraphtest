# Repository-navigation lenient recovery

**POST-HOC DIAGNOSTIC (NOT A SCORE) uses a non-contract extraction rule and does not change any run's result.**

The diagnostic asks whether the existing behaviour checks pass on the exact code recoverable from a saved implementation reply. The owner chose this rule after seeing the extraction failures. There was one implementation attempt per arm, so the diagnostic describes only those saved replies. The frozen contract rejections and original grades stand.

## Rule `lenient-recovery-3`

0. If `submission.extract(reply)` succeeds, layout is `contract`, the files are exactly those extract returned, each file is reported as fenced with no flags, and the original reply string is passed to `grade()`. For an accepted reply, `outside_lines` counts every reply line, blank or not, outside the block spans consumed by the extractor. A span starts at a path line immediately preceding a stripped ```` ```python ```` opener, or at the opener itself when there is no such path line. With an in-fence filename, the line after the opener belongs to the span, as does an immediately following second ```` ```python ```` opener. After these opening lines, the span runs through the next stripped line that is exactly ```` ``` ````. Steps 1–7 apply only when extract raises `ValueError`.
1. Split the reply on `\n` only. Every line keeps its terminator. Markers are tested on `line.strip()`. Content is never stripped, dedented, re-encoded, line-ending-converted, trimmed or completed.
2. Header lines
   - Heading is a fullmatch of `=== (\S+) ===`.
   - Tag is a fullmatch of `<file path="([^"\s]+)">`.
   - Bare is a single whitespace-free token containing a dot whose immediately following line is a fence opener (layout label `contract`).
   - Fence opener is a stripped line fullmatching ```` ```[A-Za-z0-9_+-]* ````. Fence closer is a stripped line exactly ```` ``` ````. Tag closer is a stripped line exactly `</file>`.
3. Fenced body. If the first non-blank line after a header is a fence opener (for bare headers it must be the very next line), content is exactly the lines strictly between the opener and the next fence closer. No closer → reject `incomplete block`. A line inside starting with ```` ``` ```` after stripping whitespace that is not the closer → reject `ambiguous nested fence`. For a tag header, consume the tag closer if it is the next non-blank line. If the reply ends after the fence closer with zero or more blank lines, recover the file with flag `missing_close_tag`. Any other next non-blank line → reject `missing close tag`.
4. Unfenced body. For a tag, take each line after the header up to the tag closer. A line that fullmatches the tag header pattern after stripping whitespace, or the end of the reply before the tag closer, causes a `missing close tag` rejection. A heading or bare header as defined in step 2 inside an unfenced tag body causes a `mixed layouts` rejection. For a heading followed by another header of any form, exclude exactly one blank line if it immediately precedes that header. Any earlier blank lines stay in the content. A final unfenced heading body keeps all lines through the end of the reply and gets flag `unbounded_end`. Fence lines within an unfenced body are ordinary content. Nested-fence rejection applies only inside fenced bodies.
5. Whitespace-only content → reject `empty block`. `outside_lines` counts every reply line other than a header line, fence opener, fence closer, tag closer, or file content. This includes heading separators and blank lines skipped before a fence opener or after a fenced tag body's fence closer. An unexpected fence or stray `</file>` outside a block still causes an `unexpected fence` or `unexpected close tag` rejection.
6. Paths. The name must be a key of the loaded fixture (the manifest inventory), else reject `unknown path`. A repeated name → reject `duplicate path`. No blocks → reject `no recoverable files`. More than one header form in one reply → reject `mixed layouts`. Content not UTF-8 encodable → reject `unencodable content`.
7. Running (lenient case). Recovered files outside `submission.ALLOWED` that are byte-identical to the fixture file are recorded as `unchanged_fixture_copies` and not applied. One that differs → arm is `not_runnable` with reason `changes a file outside the writable set`. No ALLOWED file left → `not_runnable` with reason `no writable file recovered`. Otherwise build canonical text with the expression below. Require `submission.extract(canonical)` to return exactly the same bytes per file with no violations, else `not_runnable` with reason `cannot be passed to the grader unaltered` (e.g. no final newline, or a line starting with a fence). The code is never patched to make it fit. Then call `grader.grade(benchmark, canonical, timeout=..., executor=...)`.

   ````python
   ''.join(f'{name}\n```python\n{content}```\n' for name in sorted(files))
   ````

For either grading path, if `grader.grade` raises an exception, the arm retains its recovery metadata and records behaviour status `grading_failed` with only the exception type name as the reason. Other behaviour fields keep their defaults. The summary counts these arms in `arms_grading_failed`, and the diagnostic continues with the remaining arms and writes the record.

The output records source and reply hashes, recovery metadata and file hashes, per-file flag lists, unchanged fixture copies, the unchanged grader's behaviour outcomes, execution health and completeness, and the original scored grades as saved. Every string reply is hashed using UTF-8 with `surrogatepass`, regardless of whether extraction or recovery succeeds. Flagged files go through the same grading path as other files, with their recovered bytes intact. The output omits reply and code text and excludes the grader's `combined` and `format_compliant` values from diagnostic behaviour. Recovery is not attempted for arms without a completed implementation and a saved response string.

The CLI refuses malformed scored records, diagnostic input records, unsupported contract versions, and missing or mismatched freeze hashes. It refuses existing outputs (including dangling symlinks), paths resolving to the input, outputs in the input directory, and outputs outside `work/local/repository-navigation`. It creates the output exclusively after building the record in memory.

From the repository root, choose a fresh output filename in a different directory from the saved record.

```sh
.venv/bin/python -m local_assistant.evaluation.repository_navigation.lenient_diagnostic \
  --record work/local/repository-navigation/scored/example-run.json \
  --output work/local/repository-navigation/diagnostics/example-run.json \
  --timeout 25
```

The default executor needs the pinned local container image and uses no network or model. Results are pending the owner's run on the real records.
