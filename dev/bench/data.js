window.BENCHMARK_DATA = {
  "lastUpdate": 1798733706228,
  "repoUrl": "https://github.com/endavis/opnsense-openapi",
  "entries": {
    "Benchmark": [
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0bcaee74470462eff33ebe1180541b126b124ee2",
          "message": "chore: adopt template logging.py and benchmarks scaffolding (merges PR #17, addresses #15)\n\nchore: adopt template logging and benchmarks scaffolding\n\nImplements the scoped plan from issue #15. Adopts only the upstream\ntemplate pieces that fill a real infrastructure gap; skips the toy\nscaffolding and pedagogical tests.\n\nAdopted from upstream (tmp/extracted/pyproject-template-main/):\n- src/opnsense_openapi/logging.py — verbatim copy of\n  src/package_name/logging.py with one prose substitution (docstring\n  package_name -> opnsense_openapi). Provides LogLevel,\n  SimpleConsoleFormatter, StructuredFileFormatter, setup_logging(),\n  get_logger(). Stdlib only.\n- tests/test_logging.py — 20 tests, import path rewritten to\n  opnsense_openapi.logging.\n- tests/benchmarks/__init__.py + conftest.py — empty package +\n  upstream docstring noting marker registration.\n\nProject-specific additions:\n- tests/benchmarks/test_bench_parser.py — benchmarks\n  ControllerParser.parse_directory() over a synthetic 8-controller\n  PHP tree.\n- tests/benchmarks/test_bench_generator.py — benchmarks\n  OpenApiGenerator.generate() over 6 synthetic in-memory\n  ApiController instances.\n\nCLI integration:\n- src/opnsense_openapi/cli.py — main() callback now accepts\n  --log-level (LogLevel | None) and --log-file (Path | None) and\n  calls setup_logging(level=log_level, log_file=log_file).\n\nDocumentation:\n- docs/reference/api.md — appended one mkdocstrings block for the\n  new opnsense_openapi.logging module.\n\nSkipped per plan (not deviations): src/package_name/core.py,\ntests/test_core.py, the Click-based tests/test_cli.py,\ntests/test_example.py, tests/benchmarks/test_bench_{core,logging}.py,\nand TestGreetProperties in tests/template/test_properties.py\n(omitted in PR #13; deferral now permanent).\n\nBehavior change: the 5 project modules using logger =\nlogging.getLogger(__name__) (generator, downloader, validator,\nclient/base, cli) were previously silent because no basicConfig()\nran. After this PR, the Typer callback runs setup_logging() on every\ninvocation, so existing logger.info() calls now produce console\noutput by default at INFO level. typer.echo() calls are unchanged.\n\nFollow-up: tools/pyproject_template/check_template_updates.py has no\nper-file exclusion mechanism, so future `manage.py check` runs will\nkeep flagging the deliberately-skipped files as drift. A separate\nissue should add a project-local exclusion list.\n\nAddresses #15\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-04-23T18:02:41+01:00",
          "tree_id": "64b82ec21f8c66b27e90d67b6cf33fb6496e27bb",
          "url": "https://github.com/endavis/opnsense-openapi/commit/0bcaee74470462eff33ebe1180541b126b124ee2"
        },
        "date": 1776963793143,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 601.3368947394046,
            "unit": "iter/sec",
            "range": "stddev: 0.003026788914165167",
            "extra": "mean: 1.6629613262518346 msec\nrounds: 659"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1048.4536124868876,
            "unit": "iter/sec",
            "range": "stddev: 0.000025112056536763823",
            "extra": "mean: 953.7856401944597 usec\nrounds: 617"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "f5b92a5af413b5c6a8308ac57ab3c5f5c7ab3015",
          "message": "chore: resolve docs/examples drift; skip upstream .py examples (merges PR #18, addresses #14)\n\nchore: resolve docs/examples drift from template sync\n\nPR #13's template sync brought in docs/examples/{README,api,add-a-feature}.md\nwith markers expanded, but those files describe code shapes that do not\nexist in this project (FastAPI service scaffolding, greet()/core.py\nwalkthrough). Per the plan attached to issue #14, formally skip the\nupstream .py examples and clean up the docs to honestly describe what\nthe project actually ships.\n\nDecision: skip upstream examples/api/, examples/advanced_usage.py,\nexamples/cli_usage.py, and upstream's examples/basic_usage.py\npermanently. The FastAPI scaffolding has no architectural fit for a\ncode-generator CLI; the example scripts target a generic-package shape.\nThe project's three OPNsense-specific scripts under examples/\n(basic_usage.py, diagnose_api.py, openapi_example.py) are correct\nas-is and remain unchanged.\n\nCleanup:\n- Rewrote docs/examples/README.md to honestly index the project's three\n  real scripts, with frontmatter shape preserved.\n- Deleted docs/examples/api.md (692-line FastAPI development guide).\n- Deleted docs/examples/add-a-feature.md (built around scaffolding\n  skipped in PR #17).\n- Removed inbound references in mkdocs.yml (2 nav entries),\n  docs/index.md (1 bullet), docs/usage/cli.md (1 link), and\n  docs/development/ai/first-5-minutes.md (1 TODO bullet, plus a stale\n  reference to upstream issue #342 that came along with it).\n- Regenerated docs/TABLE_OF_CONTENTS.md; 5 stale entries gone.\n\nPer-file exclusion follow-up (re-issued from PR #17):\ntools/pyproject_template/check_template_updates.py does not yet support\na project-local exclusion list. Until that mechanism lands, future\nmanage.py check runs will continue to flag the deliberately-skipped\nupstream files. The skip decisions are recorded in this PR and PRs\n#13/#17 rather than in tooling.\n\nAddresses #14\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-04-23T19:01:47+01:00",
          "tree_id": "97801d82952b799a3871542d37cc6ffd00c036f5",
          "url": "https://github.com/endavis/opnsense-openapi/commit/f5b92a5af413b5c6a8308ac57ab3c5f5c7ab3015"
        },
        "date": 1776967334648,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 701.8886146660558,
            "unit": "iter/sec",
            "range": "stddev: 0.0017784169900939431",
            "extra": "mean: 1.4247274839694892 msec\nrounds: 655"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1056.3101133567752,
            "unit": "iter/sec",
            "range": "stddev: 0.00006210034302666509",
            "extra": "mean: 946.6916839621737 usec\nrounds: 636"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "4eebeb5d02728d7f617f5bbbce3bfb7b32e0b799",
          "message": "docs: dissolve mkdocs.yml 'Project' nav section (merges PR #19, addresses #16)\n\nPR #13 (template sync, addresses #12) preserved a \"Project\" catch-all\nnav section in mkdocs.yml containing four legacy top-level docs\n(ARCHITECTURE.md, HEURISTICS.md, GENERATED_CLIENT_USAGE.md,\nPUBLISHING.md). Issue #16 flagged that this diverged from the upstream\npyproject-template conventions: no upstream equivalent exists, the\nfilenames used PascalCase/snake_case in a kebab-case repo, and they\nlacked the YAML frontmatter that every sibling doc carries.\n\nPer the plan in #16, dissolve the section and redistribute the four\ndocs into upstream-style groups under their kebab-case names, each with\nthe standard frontmatter.\n\nFile moves (via git mv, history preserved — use git log --follow):\n- docs/ARCHITECTURE.md         -> docs/development/architecture.md\n- docs/HEURISTICS.md           -> docs/development/heuristics.md\n- docs/GENERATED_CLIENT_USAGE.md -> docs/usage/generated-client.md\n- docs/PUBLISHING.md           -> docs/deployment/publishing.md\n\nEach moved file gained YAML frontmatter (title/description/audience/\ntags) consistent with sibling docs in its new section.\n\nNav reorganization (mkdocs.yml):\n- Removed the 5-line \"Project\" catch-all section.\n- Appended Generated Client to Usage.\n- Inserted Architecture and Heuristics after Coding Standards in\n  Development.\n- Appended Publishing after Production in Deployment.\n\nInbound-reference fixes:\n- README.md line 87 — link rewritten to docs/usage/generated-client.md.\n- docs/development/heuristics.md line 672 — internal cross-link to the\n  architecture doc rewritten in relative form (./architecture.md) now\n  that both files live in the same directory.\n\ndocs/TABLE_OF_CONTENTS.md regenerated by the pre-commit hook.\n\ngit grep across the repo (excluding TABLE_OF_CONTENTS.md and CHANGELOG)\nreturns zero matches for the old filenames; no stale references remain.\n\nClosing the PR #13 follow-up trio:\n- #15 -> PR #17 (logging.py + benchmarks)\n- #14 -> PR #18 (docs/examples drift)\n- #16 -> this PR (Project nav section)\n\nThe per-file exclusion mechanism for tools/pyproject_template/check_\ntemplate_updates.py remains an open concern (first noted in PR #17)\nbut is not part of this trio.\n\nAddresses #16\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-04-23T19:49:02+01:00",
          "tree_id": "70ed8d64108c3767ae3bd75abecc2bf84f10967d",
          "url": "https://github.com/endavis/opnsense-openapi/commit/4eebeb5d02728d7f617f5bbbce3bfb7b32e0b799"
        },
        "date": 1776970168616,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 711.4834387359151,
            "unit": "iter/sec",
            "range": "stddev: 0.001977372461971123",
            "extra": "mean: 1.405514092888359 msec\nrounds: 689"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1001.0340457820441,
            "unit": "iter/sec",
            "range": "stddev: 0.00018351343771384429",
            "extra": "mean: 998.9670223641233 usec\nrounds: 626"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2757344f0c6ac955685c8a4b7744358ca699bbe3",
          "message": "chore: complete .envrc and .envrc.local.example sync (merges PR #22, addresses #21)\n\nchore: complete .envrc and .envrc.local.example sync from PR #13\n\nPR #13 (template sync, addresses #12) section 4 explicitly listed\n.envrc and .envrc.local.example for sync but the implementation\nskipped both. Gap discovered while preparing the v0.3.0 release.\n\n.envrc — replaced project's 4-line stub with upstream's 43-line\nversion verbatim (no project-specific content to preserve):\n\n- Auto-activate .venv with helpful \"run uv sync --all-extras --dev\"\n  hint when missing.\n- Redirect dev tool caches into tmp/: UV_CACHE_DIR, RUFF_CACHE_DIR,\n  MYPY_CACHE_DIR, COVERAGE_FILE, PRE_COMMIT_HOME.\n- source_env + watch_file .envrc.local so direnv reloads on edit.\n- Load diagnostics output and tip to create .envrc.local if missing.\n\n.envrc.local.example — merged. Preserved the OPNsense credentials\nblock (annotated \"NEVER commit these!\" inline) and appended upstream's\ngeneric examples: DEBUG/LOG_LEVEL toggles, cache overrides,\nEDITOR/BROWSER, ENABLE_LSP_TOOL=1 (pairs with .claude/lsp-setup.md\nadopted in PR #13), PYRIGHT_PYTHON_DEBUG=1. Dropped upstream's generic\nAPI_KEY/DATABASE_URL placeholders since the OPNsense block already\nserves the concrete-credentials role.\n\ndiff .envrc tmp/extracted/pyproject-template-main/.envrc returns clean.\n\nAddresses #21\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-04-23T20:07:32+01:00",
          "tree_id": "d0fa5903e5cac122c6e0ef6577aa028c3024f613",
          "url": "https://github.com/endavis/opnsense-openapi/commit/2757344f0c6ac955685c8a4b7744358ca699bbe3"
        },
        "date": 1776971279916,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 759.9414122712351,
            "unit": "iter/sec",
            "range": "stddev: 0.0014054391300809775",
            "extra": "mean: 1.3158909145526132 msec\nrounds: 749"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1073.7729633212882,
            "unit": "iter/sec",
            "range": "stddev: 0.00003353340796967029",
            "extra": "mean: 931.2955663429065 usec\nrounds: 618"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e229af5ecda2b93227ae794cc4a877b6cd7300ea",
          "message": "release: v0.3.0 (merges PR #23)\n\nchore: update changelog for v0.3.0",
          "timestamp": "2026-04-23T20:11:24+01:00",
          "tree_id": "cbaaaa90ce1e45df52593f4b16cbce88f0627edb",
          "url": "https://github.com/endavis/opnsense-openapi/commit/e229af5ecda2b93227ae794cc4a877b6cd7300ea"
        },
        "date": 1776971518060,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 672.4287489347744,
            "unit": "iter/sec",
            "range": "stddev: 0.0027670595404557406",
            "extra": "mean: 1.4871464100607632 msec\nrounds: 656"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1056.3467720954902,
            "unit": "iter/sec",
            "range": "stddev: 0.000047827092106949985",
            "extra": "mean: 946.6588306189318 usec\nrounds: 614"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "1a0f2e68f02636ff8596674cf87c2a74c157eb2f",
          "message": "fix: emit snake_case controller segments in generated URL paths (merges PR #36, addresses #32)\n\nOPNsense's Mvc/Router.php converts snake_case URL segments to CamelCase\ncontroller class names. The generator was emitting collapsed-lowercase\nsegments (vlansettings), which the router does not route. Use\nto_snake_case(controller) for the URL path so multi-word controllers\n(VlanSettings, OneToOne, HasyncStatus) produce routable paths.\n\nAddresses #32\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-04-30T19:27:00+01:00",
          "tree_id": "4d637667b092106993519a76aebf9a1753655031",
          "url": "https://github.com/endavis/opnsense-openapi/commit/1a0f2e68f02636ff8596674cf87c2a74c157eb2f"
        },
        "date": 1777573653419,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 667.9211162323131,
            "unit": "iter/sec",
            "range": "stddev: 0.002973806029451714",
            "extra": "mean: 1.4971827895499337 msec\nrounds: 689"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1076.109096615372,
            "unit": "iter/sec",
            "range": "stddev: 0.000036523984238091537",
            "extra": "mean: 929.273809825831 usec\nrounds: 631"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "eab6e9e49cbe453e901f30568fcd6ce4dbb24f30",
          "message": "chore: regenerate committed specs with snake_case controller paths (merges PR #38, addresses #37)\n\nThe committed specs under src/opnsense_openapi/specs/ were generated by the\npre-#36 generator and contained unroutable collapsed-lowercase URL segments\n(e.g. /vlansettings/ instead of /vlan_settings/). PR #36 fixed the generator;\nthis PR ships the regenerated content for all 56 versions.\n\nAlso adds tools/regenerate_all_specs.sh, a small bash helper that loops over\nevery committed version, runs `opnsense-openapi generate`, and cleans the\nper-version source cache between runs.\n\nThe diff is large (~983k insertions / ~1.16M deletions) but most of it is\nunrelated drift from generator-evolution since the specs were last committed\n— enum reordering, inline-vs-$ref schema use, description-string escape\nhandling. The drift is mechanical and uniform across all 56 specs. Path\ncounts and schema counts are unchanged (e.g. 26.1.6: 738→738 paths,\n138→138 schemas).\n\nUnblocks #35 (structural lint), which was paused on a stash because it\ncannot reason about a corpus that contains unroutable paths.\n\nAddresses #37\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-04-30T20:20:32+01:00",
          "tree_id": "2e8191d679a73939b3c7115a099c7947ddf62e37",
          "url": "https://github.com/endavis/opnsense-openapi/commit/eab6e9e49cbe453e901f30568fcd6ce4dbb24f30"
        },
        "date": 1777576861871,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 713.3967195735698,
            "unit": "iter/sec",
            "range": "stddev: 0.0023627863131866224",
            "extra": "mean: 1.4017446009532342 msec\nrounds: 629"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1037.1497814071095,
            "unit": "iter/sec",
            "range": "stddev: 0.0001213683829312942",
            "extra": "mean: 964.1808906745292 usec\nrounds: 622"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "6699f60a6496fc85746ff5e473a97527182622a3",
          "message": "chore: add structural lint for spec path routing (merges PR #39, addresses #35)\n\n* chore: add structural lint for spec path routing\n\nAdds tests/test_spec_path_routing.py, the missing structural test layer\nidentified after #32 shipped 56 specs whose paths did not reverse-map to\nreal OPNsense controllers. The lint walks every path in the latest\ncommitted spec (`opnsense_openapi.list_available_specs()[-1]`), parses\neach `/api/{module}/{controller}/{action}` segment, applies\n`to_class_name(controller) + \"Controller.php\"`, and asserts the file\nexists under the matching OPNsense source archive. Module resolution\nmirrors Mvc/Router.php's case-insensitive namespace fallback so\n`/api/dhcrelay` resolves to OPNsense/DHCRelay, `/api/openvpn` to\nOPNsense/OpenVPN, etc. All failures are collected and reported in a\nsingle assertion, so a single test run surfaces every broken path.\n\nThe e2e test is gated by the new `requires_opnsense_source` pytest\nmarker and downloads the source archive via SourceDownloader on demand;\nwhen the download cannot proceed (no network) it skips with a clear\nreason. CI gains three steps that resolve the latest spec version,\ncache `tmp/opnsense_source` keyed on it, and pre-download the archive\nso the lint runs unconditionally on the newest-Python ubuntu-latest\nmatrix cell. Five unmarked unit tests over synthetic fake-tree fixtures\nexercise the path-checking helper on every CI pass with no network.\n\nAn earlier run of this lint, before #37 regenerated the committed\nspecs, correctly flagged ~120 broken paths in the not-yet-regenerated\n26.1.6 spec — concrete evidence the lint catches the regression class\nit is designed to catch.\n\nA live-API contract test (`@pytest.mark.live_opnsense`) is intentionally\nout of scope here and will be tracked as a separate follow-up issue.\n\nAddresses #35\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>\n\n* fix: make spec routing lint case-sensitive on macOS and Windows\n\nPath.is_file() succeeds for casing-mismatched lookups on case-insensitive\nfilesystems (APFS, NTFS), so the lint silently passed for\n/api/interfaces/vlansettings/ on Mac and Windows runners — fooled into\nresolving it to the real VlanSettingsController.php. Linux caught the\nregression correctly; the test suite gave a false-clean signal everywhere\nelse.\n\nSwitch to listing each Api/ directory once and comparing the expected\nfilename against the entries via Python string equality (case-sensitive\nregardless of host FS). Memoize per-Api-dir so the e2e test (~738 paths)\ndoesn't re-list the same directory hundreds of times.\n\nSurfaced by PR #39's Mac/Windows CI run.\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>\n\n---------\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-04-30T20:44:46+01:00",
          "tree_id": "78ef08c087b83dde78c39c80e03a2e3ccaf7ad40",
          "url": "https://github.com/endavis/opnsense-openapi/commit/6699f60a6496fc85746ff5e473a97527182622a3"
        },
        "date": 1777578309188,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 742.94106357881,
            "unit": "iter/sec",
            "range": "stddev: 0.0026594105053228474",
            "extra": "mean: 1.3460017880596278 msec\nrounds: 670"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1297.7538713475926,
            "unit": "iter/sec",
            "range": "stddev: 0.0000714317479856272",
            "extra": "mean: 770.56213976969 usec\nrounds: 694"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "236fd4b852046f3e300722691985c30944c86b9f",
          "message": "chore: add live-API contract test for spec path routing (merges PR #41, addresses #40)\n\nAdds tests/test_live_opnsense.py with one opt-in live test\n(@pytest.mark.live_opnsense) and 13 unmarked unit tests for the\nmodule-level helpers. The live test is the runtime counterpart to the\nstructural lint shipped in PR #39: it samples ~25 read-only ops from\nthe matching committed spec and asserts each returns non-404 with a\ntop-level JSON type matching the operation's declared response schema.\nRegisters the live_opnsense marker in pyproject.toml and replaces the\n\"Out of Scope\" placeholder in docs/development/ci-cd-testing.md with\na full section on opt-in usage, env vars, and the version-match rule.\n\nAddresses #40",
          "timestamp": "2026-05-01T10:43:31+01:00",
          "tree_id": "794bb68102572a15a4edb1f36aa95205f948b098",
          "url": "https://github.com/endavis/opnsense-openapi/commit/236fd4b852046f3e300722691985c30944c86b9f"
        },
        "date": 1777628635401,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 694.1598461530377,
            "unit": "iter/sec",
            "range": "stddev: 0.003123927576018635",
            "extra": "mean: 1.440590384969538 msec\nrounds: 652"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1034.9339174791967,
            "unit": "iter/sec",
            "range": "stddev: 0.0000762613517624311",
            "extra": "mean: 966.245267558449 usec\nrounds: 598"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e092f298675d810c70574590cb6f2a56479843d3",
          "message": "refactor: stabilize generated-client module path; add floor spec matching (merges PR #42, addresses #34)\n\nFix two failure modes observed against a 26.1.6_2 box during direct-API\nintegration:\n\n1. Wrong-direction matching. find_best_matching_spec(\"25.7.5\") against\n   committed [25.7.4, 25.7.6, 25.7.7] previously returned 25.7.7 and the\n   generated client surfaced endpoints the box did not have. Default\n   selection now returns the highest committed spec at or below the\n   request (floor matching).\n\n2. Module-path churn across security patches. The auto-generator keyed\n   its output directory off the raw user-supplied version, so each\n   security-patch boot (26.1.6_1, 26.1.6_2, ...) wrote a fresh\n   generated/v26_1_6_N/ even though the resolver mapped them all to\n   opnsense-26.1.6.json. The generated directory is now keyed off the\n   resolved spec version, collapsing these to a single\n   generated/v26_1_6/.\n\nAdds a public version_from_spec_path helper and a private\n_resolved_module_dir helper shared by _auto_generate_client and the\nOPNsenseClient.api property so both stay in lock-step. _version_key\nnow strips trailing _N suffixes; the OpenAPI surface does not change\nbetween security patches of the same release.\n\nThe four CLI call sites were audited and require no code change — floor\nis the correct default for validate, build-client, and serve-docs; the\nno-version fallback exact-matches and is mode-irrelevant.\n\nDocuments the decision in ADR-0001 and adds a dedicated docs page at\ndocs/development/spec-version-resolution.md.\n\nBREAKING CHANGE: find_best_matching_spec(version) now defaults to\nmode=\"floor\" instead of returning the highest committed\nmajor.minor.x. Callers that need the prior behavior must pass\nmode=\"highest\" explicitly. Floor mode also raises FileNotFoundError\nwhen no committed spec is at or below the request, instead of\nsilently returning a spec above the box.",
          "timestamp": "2026-05-01T11:21:08+01:00",
          "tree_id": "c7cd0e3a5716f1aaf14fc2a8451f70665a7a28b5",
          "url": "https://github.com/endavis/opnsense-openapi/commit/e092f298675d810c70574590cb6f2a56479843d3"
        },
        "date": 1777630890774,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 728.1453646223947,
            "unit": "iter/sec",
            "range": "stddev: 0.0015556807742247057",
            "extra": "mean: 1.3733521472303611 msec\nrounds: 686"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1066.2471660505275,
            "unit": "iter/sec",
            "range": "stddev: 0.000038855413152686406",
            "extra": "mean: 937.868846774137 usec\nrounds: 620"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a9dd688b07f0f683ce2ce1a1662e46bd4cebf1ff",
          "message": "fix: distinguish codegen failure modes in OPNsenseClient.api (merges PR #43, addresses #33)\n\nAddresses #33",
          "timestamp": "2026-05-01T11:42:24+01:00",
          "tree_id": "83439a8d2207827e8ba03bd28ac4c9388b14be56",
          "url": "https://github.com/endavis/opnsense-openapi/commit/a9dd688b07f0f683ce2ce1a1662e46bd4cebf1ff"
        },
        "date": 1777632179353,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 712.926401280721,
            "unit": "iter/sec",
            "range": "stddev: 0.0017931820177125356",
            "extra": "mean: 1.4026693333331068 msec\nrounds: 669"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1043.1382914109306,
            "unit": "iter/sec",
            "range": "stddev: 0.000020321405347567683",
            "extra": "mean: 958.6456639870995 usec\nrounds: 622"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "9fb463b6f3f7705f04fafc225a85475563368711",
          "message": "fix: raise APIResponseError on non-JSON responses in post() (merges PR #45, addresses #44)\n\nAddresses #44",
          "timestamp": "2026-05-01T12:13:57+01:00",
          "tree_id": "25012e6de41455ee5e7b52366db72d45b3cd4d6e",
          "url": "https://github.com/endavis/opnsense-openapi/commit/9fb463b6f3f7705f04fafc225a85475563368711"
        },
        "date": 1777634059541,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 771.0313510565027,
            "unit": "iter/sec",
            "range": "stddev: 0.001978519064057935",
            "extra": "mean: 1.2969641229630338 msec\nrounds: 675"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1306.545407311797,
            "unit": "iter/sec",
            "range": "stddev: 0.00004494363860923169",
            "extra": "mean: 765.3771498515993 usec\nrounds: 674"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "96465f5cee4c5d32e5387e7cad73f100dba4c1ee",
          "message": "chore: lift test coverage to 79.82% (PR-b of #6 plan) (merges PR #46, addresses #6)\n\nchore: lift coverage to 79.82% via APIWrapper and OPNsenseClient tests\n\nAdds two new test modules and fixes the doit coverage placeholder bug:\n\n- tests/test_openapi.py (36 tests) covers APIWrapper construction,\n  endpoint discovery, schema introspection with $ref resolution,\n  _build_sample_from_schema, validate_body, call_endpoint, and\n  suggest_parameters. Lifts openapi.py from 26.82% to 97.96%.\n\n- tests/test_client_base.py (17 tests) fills OPNsenseClient paths\n  not covered by the existing tests/test_client.py: get/post happy\n  and error paths, the detect_version() three-endpoint fallback\n  chain, the openapi lazy-load property, list_endpoints, and\n  close/__exit__. Lifts client/base.py from 60.00% to 91.33%.\n\n- tools/doit/testing.py: replace --cov=package_name (an unsubstituted\n  pyproject-template placeholder that caused doit coverage to report\n  0.00%) with --cov=opnsense_openapi. doit coverage now reports real\n  numbers, which is what makes ratcheting fail_under measurable.\n\n- pyproject.toml: bump [tool.coverage.report] fail_under from 60 to\n  70 as the intermediate PR-b ratchet. PR-c will bump it to 80.\n\nTotal coverage 61.86% -> 79.82%. PR-b of the multi-PR plan on #6.\nPR-c (cli.py + generator branches + final ratchet to 80) follows.\n\nAddresses #6",
          "timestamp": "2026-05-01T12:33:35+01:00",
          "tree_id": "43db6f3507aa0464263b44a07d2e3676cf1a433c",
          "url": "https://github.com/endavis/opnsense-openapi/commit/96465f5cee4c5d32e5387e7cad73f100dba4c1ee"
        },
        "date": 1777635242971,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 535.6162087744807,
            "unit": "iter/sec",
            "range": "stddev: 0.0044915341569864995",
            "extra": "mean: 1.867008472891541 msec\nrounds: 664"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1069.5424102187455,
            "unit": "iter/sec",
            "range": "stddev: 0.00003122011269822412",
            "extra": "mean: 934.9792868853862 usec\nrounds: 610"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "fc4081a3c55ae054edd1ac40e5686ae9fa5aa4fe",
          "message": "chore: lift test coverage to 95.72% and ratchet threshold to 80% (PR-c of #6 plan) (merges PR #47, addresses #6)\n\nFinal ratchet of the multi-PR plan to meet the 80% project coverage policy.\nPR-b (#46) shipped the doit-coverage placeholder fix, APIWrapper /\nOPNsenseClient tests, and the 60 -> 70 ratchet. This PR finishes the work\nand closes #6.\n\nTests:\n- tests/test_cli_comprehensive.py: +17 tests for setup orchestration,\n  build-client install hint / auto-detect / no-spec / --overwrite / --output,\n  and validate detected-version / no-version / SKIPPED / long-path-truncation.\n- tests/test_openapi_generator_advanced.py: +22 tests covering\n  _parse_xml_model, _find_and_parse_model, _resolve_external_enums (6\n  branches), _add_path_to_spec heuristics, _parse_model_nodes edge cases,\n  and _get_xml_tag_text.\n- tests/test_cli_serve_docs.py (new): 6 tests for serve_docs pre-Flask\n  error paths (--list, --no-auto-detect without --version, missing flask\n  install hint, explicit-version no-spec, no-specs-at-all, auto-detect-fallback).\n\nCoverage exclusions:\n- src/opnsense_openapi/cli.py: # pragma: no cover on api_spec, proxy,\n  proxy_options, and index Flask route handlers in serve_docs (interactive\n  HTTP closures registered with the running Flask app, exercised only via\n  live HTTP requests, not unit-testable), plus the blocking flask_app.run()\n  call. All non-Flask code paths in serve_docs remain covered.\n\nThreshold:\n- pyproject.toml: [tool.coverage.report] fail_under raised from 70 to 80,\n  the project policy target.\n\nCoverage delta:\n- cli.py: 42.22% -> 94.64% (statements 317 -> 278 due to pragmas).\n- generator/openapi_generator.py: 72.00% -> 97.82%.\n- Total: 79.82% -> 95.72%.\n\nAddresses #6",
          "timestamp": "2026-05-01T13:02:36+01:00",
          "tree_id": "2e2a4c9621e44d64378b93a91b361049ad39689a",
          "url": "https://github.com/endavis/opnsense-openapi/commit/fc4081a3c55ae054edd1ac40e5686ae9fa5aa4fe"
        },
        "date": 1777636985113,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 676.8707791804411,
            "unit": "iter/sec",
            "range": "stddev: 0.003162988962433967",
            "extra": "mean: 1.4773868672700061 msec\nrounds: 663"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1076.2618124666385,
            "unit": "iter/sec",
            "range": "stddev: 0.000026533348919206816",
            "extra": "mean: 929.1419507936852 usec\nrounds: 630"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "979eb89ebb68cf0ccd7a4cbe17ecddd2fec2c5a4",
          "message": "chore: sync to latest pyproject-template (0cdab3e3 → 170df8c9) (merges PR #49, addresses #48)\n\n* chore: sync cluster 1 — pyproject.toml dep version bumps + benchmarks ruff ignore (#48)\n\nCluster 1 of pyproject-template sync (170df8c9):\n- Bumped dev deps: ruff>=0.15.11, mkdocstrings>=1.0.4, pyproject-fmt>=2.21.1, hypothesis>=6.152.1\n- Added tests/benchmarks/*.py ruff per-file-ignore for ANN401 (benchmark fixture has no py.typed)\n- Preserved: project name/deps, ui extra, custom markers (live_opnsense, requires_opnsense_source),\n  fail_under=80, project-specific exclusions (generated/, jsonschema overrides)\n- tools/doit/testing.py: no change required — already has --cov=opnsense_openapi from PR #46\n\nPre-existing test failures in tests/template/test_pyproject_template_main.py\n(test_get_recommended_action_*) are unrelated and will be addressed when the\nsync tool itself is replaced in cluster 2.\n\n* chore: sync cluster 2 — adopt new pyproject_template tooling and matching template tests (#48)\n\nAdopt upstream tools/pyproject_template/{manage,check_template_updates,cleanup,setup_repo,utils}.py\nand the corresponding test files. Adds new test_check_template_updates.py for the\nnew sync-tool-side coverage.\n\nNote: test_get_recommended_action_outdated_template and\ntest_get_recommended_action_up_to_date will fail until tmp/extracted/ is cleaned\nup by the final manage.py sync step. These are environmental — the assertions\nare correct against an empty tree.\n\ntest_properties.py left at the project-customized version (omits\nTestGreetProperties; package_name.core scaffolding is not adopted in this project).\n\nAddresses #48\n\nCo-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>\n\n* chore: sync cluster 3 — adopt upstream doit task modules and matching tests (#48)\n\nAdopt upstream tools/doit/{base,docs,github,install_tools,quality,release,security}.py\nalong with new and updated tests for those modules. project.py and testing.py\nare project-specific and untouched.\n\nWatchpoints verified:\n- tools/doit/project.py byte-identical to main\n- tools/doit/testing.py keeps --cov=opnsense_openapi (unchanged)\n\nAddresses #48\n\nCo-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>\n\n* chore: sync cluster 4 — adopt upstream workflow + GitHub config updates (#48)\n\nAdopt:\n- .github/workflows/codeql.yml — bump codeql-action init/analyze to @v4\n- .github/workflows/pr-checks.yml — explicit minimal permissions block\n- .github/dependabot.yml — 7-day cooldown defending against fast-yanked supply-chain attacks (security PRs bypass)\n- .github/CONTRIBUTING.md — substantial docs updates re: GitHub App vs PAT release auth, dependabot auto-merge prerequisites, new release CLI flag combinations\n\ntests/test_codeql_workflow.py — updated v3 assertions to v4 to match the\ncodeql-action bump. (Test documents repo's actual pinned version.)\n\nSkip with project-specific reasons:\n- ci.yml — only differs by --cov=package_name vs --cov=opnsense_openapi (project value preserved)\n- breaking-change-detection.yml, release.yml, testpypi.yml — only differ on package name placeholder\n- dependabot-automerge.yml — keep our request-rebase scheduled job\n- CODEOWNERS, SECURITY.md — only placeholder differences\n\nAddresses #48\n\nCo-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>\n\n* chore: sync cluster 5 — adopt upstream documentation updates (#48)\n\nTake upstream verbatim for template-managed docs:\n- docs/decisions/{9002,9014,9015,README}.md — ADRs\n- docs/deployment/{development,production}.md\n- docs/development/AI_SETUP.md\n- docs/development/ai/{architectural-conventions,command-blocking,enforcement-principles,first-5-minutes,slash-commands}.md\n- docs/development/{ci-cd-testing,dependabot-automerge,doit-tasks-reference,extensions,github-repository-settings,install-tools-framework,release-and-automation,tooling-roles}.md\n- docs/template/{manage,new-project}.md — covers new sync-exclude.toml mechanism, three trusted publishers\n\nSkip (project-specific or placeholder-only diff):\n- docs/decisions/0001-*.md, docs/development/{architecture,heuristics,spec-version-resolution}.md\n- docs/deployment/publishing.md, docs/usage/generated-client.md\n- docs/examples/README.md (OPNsense-specific content), docs/getting-started/installation.md, docs/index.md\n- docs/reference/api.md (custom API reference), docs/TABLE_OF_CONTENTS.md\n- docs/usage/{basics,cli}.md (placeholder-only diffs)\n- docs/examples/{add-a-feature,api}.md (upstream-only template scaffolds, irrelevant to this project)\n\nAddresses #48\n\nCo-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>\n\n* chore: sync cluster 6 — adopt AI infrastructure (.agents/, .gemini/, .codex/) (#48)\n\nNew files / additions from upstream:\n- .agents/skills/{plan-issue,implement,finalize}/ — Codex skills\n- .gemini/commands/{finalize,implement,plan-issue-stdout}.md — standalone Gemini workflow\n- tests/template/test_ai_agent_assets.py — smoke tests for the new AI assets\n\nUpdates from upstream:\n- .codex/config.toml — current schema (codex_hooks feature, removed obsolete approval_policy/shell_env_policy tables)\n- .gemini/commands/plan-issue.md — clarifies dual workflow modes\n- .claude/commands/plan-both.md — calls /plan-issue-stdout for Gemini half so it doesn't post to GitHub\n- AGENTS.md — Gemini standalone workflow + Codex skills directory in AI Config Directories table\n\nSkip with project-specific reasons:\n- README.md, mkdocs.yml — wholesale project content / nav, not template-managed\n- .envrc.local.example — OPNsense credentials specific\n- .gitignore, CHANGELOG.md, LICENSE — project additions only / project-specific values\n- tests/test_cli.py, test_core.py, test_example.py (upstream-only) — placeholder package_name modules\n- tests/benchmarks/test_bench_core.py, test_bench_logging.py — reference package_name.core.greet\n- tests/conftest.py, test_logging.py — placeholder-only diffs (test_logging) or project-specific fixtures (conftest)\n- tests/test_dependabot_automerge_workflow.py — asserts schedule/workflow_dispatch present (we keep request-rebase job)\n- .claude/CLAUDE.md, .claude/lsp-setup.md — placeholder-only diffs\n\nAddresses #48\n\nCo-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>\n\n* chore: sync cluster 6 — mark template sync at 170df8c9 (#48)\n\nUpdate .config/pyproject_template/settings.toml to record the new sync point\nand add the new .config/pyproject_template/sync-exclude.toml hand-managed\nexclusion list (introduced upstream in this sync cycle).\n\nThe exclude list captures the 56 files where this project deliberately\ndiverges from the template (project-specific source under\nsrc/opnsense_openapi, OPNsense-specific examples and docs, root configs that\nare merged manually, files where the only diff is placeholder substitution).\nAfter applying the exclude list, manage.py check reports zero remaining diff.\n\nAddresses #48\n\nCo-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>\n\n---------\n\nCo-authored-by: Claude Opus 4.7 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-05-01T15:22:05+01:00",
          "tree_id": "fad671c01e8dffa691ec1d3f08a7e1a033967a5b",
          "url": "https://github.com/endavis/opnsense-openapi/commit/979eb89ebb68cf0ccd7a4cbe17ecddd2fec2c5a4"
        },
        "date": 1777645359205,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 456.581519339514,
            "unit": "iter/sec",
            "range": "stddev: 0.0066499736277567415",
            "extra": "mean: 2.190189391472939 msec\nrounds: 516"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1314.0690006451703,
            "unit": "iter/sec",
            "range": "stddev: 0.000021111587276449484",
            "extra": "mean: 760.9950463096144 usec\nrounds: 691"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e88d1a86319d9fcdd0cdc0c0e89c04f96f09b526",
          "message": "release: v0.4.0 (merges PR #50)\n\nchore: update changelog for v0.4.0",
          "timestamp": "2026-05-01T15:27:16+01:00",
          "tree_id": "1faf66117e36c12925e003038035ad0a4f838a0e",
          "url": "https://github.com/endavis/opnsense-openapi/commit/e88d1a86319d9fcdd0cdc0c0e89c04f96f09b526"
        },
        "date": 1777645659557,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 753.5454420778502,
            "unit": "iter/sec",
            "range": "stddev: 0.0018398763918966493",
            "extra": "mean: 1.3270599809383334 msec\nrounds: 682"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1073.3649296805359,
            "unit": "iter/sec",
            "range": "stddev: 0.00006004788334294525",
            "extra": "mean: 931.6495931142716 usec\nrounds: 639"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "74be8b22273755b42fd9bd29d226f5da4f1c99af",
          "message": "chore: sync dev tooling, deps & CI to pyproject-template (PR 1 of 4) (merges PR #65, addresses #64)\n\nchore: sync dev tooling, deps & CI to pyproject-template (PR 1/4, #64)\n\nPR 1 of 4 of the pyproject-template sync (170df8c9 -> e3d32ea): doit task framework, dev/security dependency pins, pre-commit config, and CI workflow. Wiring audit into 'doit check' surfaced CVEs; bumped transitive idna and urllib3 in uv.lock. Project-specific config preserved (runtime deps, --cov=opnsense_openapi, fail_under=80, hatch-vcs versioning).\n\nAddresses #64\n\nCo-authored-by: Claude Opus 4.8 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-06-03T15:47:26+01:00",
          "tree_id": "22192fd1dc65fb2a5a12fd33da018727f7a7e0b9",
          "url": "https://github.com/endavis/opnsense-openapi/commit/74be8b22273755b42fd9bd29d226f5da4f1c99af"
        },
        "date": 1780498073064,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 718.301400569596,
            "unit": "iter/sec",
            "range": "stddev: 0.001782882021405116",
            "extra": "mean: 1.3921732565285598 msec\nrounds: 651"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1055.5522976455347,
            "unit": "iter/sec",
            "range": "stddev: 0.000049429393828772644",
            "extra": "mean: 947.3713450584618 usec\nrounds: 597"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5f25ee650c33dac4dd499f83dd76f46781b7999d",
          "message": "chore: sync AI hooks to pyproject-template (PR 2 of 4) (merges PR #66, addresses #64)\n\nchore: sync AI hooks to pyproject-template (PR 2/4, #64)\n\nPR 2 of 4 of the pyproject-template sync. Adds the new AI hook scripts (checkpoint/restore, context-mode, cbm, bash-ban) plus their tests, and merges the additive block-dangerous-commands update. Only safe defaults are wired in .claude/settings.json; cbm-*, context-mode-*, and bash-ban-raw-tools ship present-but-unwired (opt-in; cbm gate is fail-closed). Preserved project statusLine, ruff-fix-on-edit wiring, and the Gemini tool allow-list.\n\nAddresses #64\n\nCo-authored-by: Claude Opus 4.8 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-06-03T16:49:13+01:00",
          "tree_id": "d81d04930ec379ac324b9d277d1a506f0c28cdb8",
          "url": "https://github.com/endavis/opnsense-openapi/commit/5f25ee650c33dac4dd499f83dd76f46781b7999d"
        },
        "date": 1780501781731,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 476.960619838714,
            "unit": "iter/sec",
            "range": "stddev: 0.006354842160326274",
            "extra": "mean: 2.0966091505377396 msec\nrounds: 651"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 860.3945339135701,
            "unit": "iter/sec",
            "range": "stddev: 0.00027997549107271744",
            "extra": "mean: 1.1622574999999404 msec\nrounds: 432"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ef69d4926fae2fdb47cce610b9a7c6a76648ff06",
          "message": "chore: sync command/skill workflow to pyproject-template (PR 3 of 4) (merges PR #67, addresses #64)\n\nchore: sync command/skill workflow to pyproject-template (PR 3/4, #64)\n\nPR 3 of 4 of the pyproject-template sync. Replaces the old flat workflow commands with the template's namespaced agent-grid layout across .claude/commands, .gemini/commands (.toml), .agents/skills, .github/skills, and .copilot/commands. Rewrites command references in AGENTS.md/.claude/CLAUDE.md/GEMINI.md/.copilot/README.md while preserving project-specific content. BREAKING: slash commands rename (/plan-issue->/claude:plan, /finalize->/ghi-finalize, etc.). Adds delegation-matrix + asset tests. Remaining doc prose updates are PR 4.\n\nAddresses #64\n\nCo-authored-by: Claude Opus 4.8 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-06-03T18:30:05+01:00",
          "tree_id": "fb6fa340b3d31e421a446f0c19889c9ee80cb9db",
          "url": "https://github.com/endavis/opnsense-openapi/commit/ef69d4926fae2fdb47cce610b9a7c6a76648ff06"
        },
        "date": 1780507835108,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 729.1773249486035,
            "unit": "iter/sec",
            "range": "stddev: 0.00172353430578123",
            "extra": "mean: 1.3714085254509054 msec\nrounds: 609"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1061.2347424471534,
            "unit": "iter/sec",
            "range": "stddev: 0.00003515886542275886",
            "extra": "mean: 942.2985886176801 usec\nrounds: 615"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "51c731b6f159473ad29a74783a4eebeddd5b5798",
          "message": "chore: sync docs, statusline & record sync point (PR 4 of 4) (merges PR #68, addresses #64)\n\nchore: sync docs, statusline & record template sync point (PR 4/4, #64)\n\nFinal PR of the pyproject-template sync (170df8c9 -> e3d32ea). Syncs remaining docs (incl. full rewrites PR 3 only touched minimally), adds 3 new ai docs, the claude-usage statusline add-on, and 2 new tests. Also closes 5 e3d32ea-drift files missed by the per-PR dir scoping (.claude/agents/implement-worker.md, .claude/rules, .gemini/policies, .gemini/rules, .github/instructions). Records the sync point in settings.toml; manage.py check now reports no differences beyond sync-exclude.toml.\n\nAddresses #64\n\nCo-authored-by: Claude Opus 4.8 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-06-03T21:51:04+01:00",
          "tree_id": "75510abf4e94361ff4721a06a58134d9dc0d2b89",
          "url": "https://github.com/endavis/opnsense-openapi/commit/51c731b6f159473ad29a74783a4eebeddd5b5798"
        },
        "date": 1780519900443,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 727.9959817211027,
            "unit": "iter/sec",
            "range": "stddev: 0.001679768597539712",
            "extra": "mean: 1.373633955555407 msec\nrounds: 675"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1062.6051955204614,
            "unit": "iter/sec",
            "range": "stddev: 0.00002816927820900677",
            "extra": "mean: 941.0832962379809 usec\nrounds: 638"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8735cf34252d39d12556e779a4afd70da7838d2d",
          "message": "chore(deps): bump the dev-dependencies group across 1 directory with 2 updates (merges PR #62)\n\nBumps the dev-dependencies group with 2 updates in the / directory: [ruff](https://github.com/astral-sh/ruff) and [mypy](https://github.com/python/mypy).\n\n\nUpdates `ruff` from 0.15.12 to 0.15.14\n- [Release notes](https://github.com/astral-sh/ruff/releases)\n- [Changelog](https://github.com/astral-sh/ruff/blob/main/CHANGELOG.md)\n- [Commits](https://github.com/astral-sh/ruff/compare/0.15.12...0.15.14)\n\nUpdates `mypy` from 1.20.2 to 2.1.0\n- [Changelog](https://github.com/python/mypy/blob/master/CHANGELOG.md)\n- [Commits](https://github.com/python/mypy/compare/v1.20.2...v2.1.0)\n\n---\nupdated-dependencies:\n- dependency-name: mypy\n  dependency-version: 2.1.0\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n  dependency-group: dev-dependencies\n- dependency-name: ruff\n  dependency-version: 0.15.13\n  dependency-type: direct:production\n  update-type: version-update:semver-patch\n  dependency-group: dev-dependencies\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-06-04T12:37:49+01:00",
          "tree_id": "ff745a501e9cb10fca875e82fc39bb2b276b3e0c",
          "url": "https://github.com/endavis/opnsense-openapi/commit/8735cf34252d39d12556e779a4afd70da7838d2d"
        },
        "date": 1780573095889,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 711.2564625785689,
            "unit": "iter/sec",
            "range": "stddev: 0.0021327094879328152",
            "extra": "mean: 1.405962620535817 msec\nrounds: 672"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1059.0611190220086,
            "unit": "iter/sec",
            "range": "stddev: 0.000046649829925217776",
            "extra": "mean: 944.2325679215297 usec\nrounds: 611"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "7581eb0c613dec1a1cd5a1203ad81b8785a8f1ae",
          "message": "feat: expose proxy/transport configuration on OPNsenseClient (merges PR #69, addresses #63)\n\nAdd proxy, trust_env, transport, mounts, and session params to\nOPNsenseClient.__init__, threaded into the underlying httpx.Client.\nIncludes session-ownership guard on close(), 14 new tests, docs, and\nhttpx floor bump to >=0.28.0 with new [socks] optional extra.\n\nCo-authored-by: Claude Opus 4.8 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-06-04T13:43:08+01:00",
          "tree_id": "168997c7cc4703a93df8fa184a81703bfd845448",
          "url": "https://github.com/endavis/opnsense-openapi/commit/7581eb0c613dec1a1cd5a1203ad81b8785a8f1ae"
        },
        "date": 1780577012678,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 771.0616354653102,
            "unit": "iter/sec",
            "range": "stddev: 0.001955514255176646",
            "extra": "mean: 1.2969131830771647 msec\nrounds: 650"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1275.4011323341663,
            "unit": "iter/sec",
            "range": "stddev: 0.000017587568792331407",
            "extra": "mean: 784.0670473373793 usec\nrounds: 676"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "fed7eaad17adec239f2e164cc75a2922c1e2d217",
          "message": "release: v0.5.0 (merges PR #70)\n\nchore: update changelog for v0.5.0",
          "timestamp": "2026-06-04T13:51:16+01:00",
          "tree_id": "e5e2e9a0d4f6d248cba2fc2411e362ca9ef54154",
          "url": "https://github.com/endavis/opnsense-openapi/commit/fed7eaad17adec239f2e164cc75a2922c1e2d217"
        },
        "date": 1780577499933,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 746.982343204694,
            "unit": "iter/sec",
            "range": "stddev: 0.0020845900758643936",
            "extra": "mean: 1.3387197289159647 msec\nrounds: 664"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1278.5584010421958,
            "unit": "iter/sec",
            "range": "stddev: 0.00005246989586733165",
            "extra": "mean: 782.1308742603126 usec\nrounds: 676"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "013c2d5a1177058ec6485caf0f82c9911078cd85",
          "message": "chore(deps): bump cryptography and msgpack to patch pip-audit CVEs (merges PR #87, addresses #86)\n\nResolve the two advisories that made `doit check` fail at the audit task:\n\n- cryptography 46.0.7 -> 49.0.0 (GHSA-537c-gmf6-5ccf)\n- msgpack 1.1.2 -> 1.2.1 (GHSA-6v7p-g79w-8964)\n\nBoth are transitive dev/security-tooling dependencies (twine -> keyring ->\nsecretstorage, and pip-audit[filecache] -> cachecontrol), so only uv.lock\nchanges; no runtime or public API impact.\n\nAddresses #86\n\nCo-authored-by: Claude Opus 4.8 (1M context) <noreply@anthropic.com>",
          "timestamp": "2026-07-01T11:22:32+01:00",
          "tree_id": "0400b82369a1d0621d8ec284c23f27fe4a563365",
          "url": "https://github.com/endavis/opnsense-openapi/commit/013c2d5a1177058ec6485caf0f82c9911078cd85"
        },
        "date": 1782901462129,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 726.1144261642394,
            "unit": "iter/sec",
            "range": "stddev: 0.0017723701215827618",
            "extra": "mean: 1.377193406392687 msec\nrounds: 657"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1011.598507638973,
            "unit": "iter/sec",
            "range": "stddev: 0.00013797526277253472",
            "extra": "mean: 988.5344753364222 usec\nrounds: 446"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "bbdfc51be141dc943c5b3ac5090eed57336b4a73",
          "message": "chore(deps): bump actions/cache from 5 to 6 (merges PR #82)\n\nBumps [actions/cache](https://github.com/actions/cache) from 5 to 6.\n- [Release notes](https://github.com/actions/cache/releases)\n- [Changelog](https://github.com/actions/cache/blob/main/RELEASES.md)\n- [Commits](https://github.com/actions/cache/compare/v5...v6)\n\n---\nupdated-dependencies:\n- dependency-name: actions/cache\n  dependency-version: '6'\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-07-01T13:05:38+01:00",
          "tree_id": "82bd247a86d986534215a3c76b4e348482b5fc8c",
          "url": "https://github.com/endavis/opnsense-openapi/commit/bbdfc51be141dc943c5b3ac5090eed57336b4a73"
        },
        "date": 1782907566087,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 713.7132544014804,
            "unit": "iter/sec",
            "range": "stddev: 0.002132792879770144",
            "extra": "mean: 1.40112292133148 msec\nrounds: 661"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1073.4795301443057,
            "unit": "iter/sec",
            "range": "stddev: 0.00005998808545395961",
            "extra": "mean: 931.550133858232 usec\nrounds: 635"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "bf03404014b825830ce824a8d045ffd5ba277646",
          "message": "chore(deps): bump codecov/codecov-action from 6 to 7 (merges PR #71)\n\nBumps [codecov/codecov-action](https://github.com/codecov/codecov-action) from 6 to 7.\n- [Release notes](https://github.com/codecov/codecov-action/releases)\n- [Changelog](https://github.com/codecov/codecov-action/blob/main/CHANGELOG.md)\n- [Commits](https://github.com/codecov/codecov-action/compare/v6...v7)\n\n---\nupdated-dependencies:\n- dependency-name: codecov/codecov-action\n  dependency-version: '7'\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-07-01T13:09:42+01:00",
          "tree_id": "af013d1a02164a966aa7d2b627fbe09b6320a518",
          "url": "https://github.com/endavis/opnsense-openapi/commit/bf03404014b825830ce824a8d045ffd5ba277646"
        },
        "date": 1782907812210,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 1147.325499774913,
            "unit": "iter/sec",
            "range": "stddev: 0.003153393937740669",
            "extra": "mean: 871.5922379448415 usec\nrounds: 954"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 2166.4831266065476,
            "unit": "iter/sec",
            "range": "stddev: 0.0000069516307330562185",
            "extra": "mean: 461.57756214161776 usec\nrounds: 1046"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "87ac0868175ad5b4319b18fe24ec5e6e33200707",
          "message": "chore(deps): bump pymdown-extensions from 10.21.3 to 11.0 (merges PR #89)\n\nBumps [pymdown-extensions](https://github.com/facelessuser/pymdown-extensions) from 10.21.3 to 11.0.\n- [Release notes](https://github.com/facelessuser/pymdown-extensions/releases)\n- [Commits](https://github.com/facelessuser/pymdown-extensions/compare/10.21.3...11.0)\n\n---\nupdated-dependencies:\n- dependency-name: pymdown-extensions\n  dependency-version: '11.0'\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-07-06T12:50:21+01:00",
          "tree_id": "94ea09bcf26aa6edef15bf5fb57f66efdd6053a7",
          "url": "https://github.com/endavis/opnsense-openapi/commit/87ac0868175ad5b4319b18fe24ec5e6e33200707"
        },
        "date": 1783338644739,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 464.7762895665127,
            "unit": "iter/sec",
            "range": "stddev: 0.0062206945132050676",
            "extra": "mean: 2.151572751124373 msec\nrounds: 667"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1045.9223167885534,
            "unit": "iter/sec",
            "range": "stddev: 0.0001757882920083",
            "extra": "mean: 956.0939507156178 usec\nrounds: 629"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "542b5b9e23a6cdf02b7540bb921b8089119cab71",
          "message": "chore: upgrade dependencies with known vulnerabilities (merges PR #112, addresses #111)\n\nUpgrade anyio, certifi, cryptography, filelock, mkdocs-material, pip,\nurllib3, virtualenv and werkzeug in uv.lock to versions without known\nadvisories so `doit audit` (and `doit check`) passes again.\n\nAddresses #111\n\n\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-26T00:59:45Z",
          "tree_id": "a3ed86b04ae3fbeb7ebd01c0d0577b4311249c23",
          "url": "https://github.com/endavis/opnsense-openapi/commit/542b5b9e23a6cdf02b7540bb921b8089119cab71"
        },
        "date": 1792976408984,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 857.8246596784386,
            "unit": "iter/sec",
            "range": "stddev: 0.00006889758016014924",
            "extra": "mean: 1.1657393952452437 msec\nrounds: 673"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1284.7421970607907,
            "unit": "iter/sec",
            "range": "stddev: 0.00002971747702829049",
            "extra": "mean: 778.3662763531714 usec\nrounds: 702"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "4f0c77b184da8a8f370059b3b46669568e0f28ad",
          "message": "chore: synchronize with pyproject-template (step 1 of 2) (merges PR #122, addresses #113)\n\nSyncs template e3d32ea -> 0b60a90 (2026-09-06). Step 2 (0b60a90 -> main)\nfollows in a separate PR.\n\nSyncs the following template improvements:\n- endavis/pyproject-template#641, #642, #643, #673 (Antigravity CLI support)\n- endavis/pyproject-template#714 (remove Gemini CLI support)\n- endavis/pyproject-template#699, #706, #707, #722 (dangerous-command and Codex hook fixes)\n- endavis/pyproject-template#705, #709, #732 (wider doit check, config-driven coverage gate)\n- endavis/pyproject-template#711, #786 (per-stack rule files, loaded)\n- endavis/pyproject-template#715, #716, #717, #776 (strict docs, link/path tests)\n- endavis/pyproject-template#720 (model pins), #723 (secret-exposure controls)\n- endavis/pyproject-template#733, #734, #735 (template-owned tests, roster-aware agent tests)\n- endavis/pyproject-template#737 (no Hypothesis deadline in CI)\n- endavis/pyproject-template#740 (download integrity), #742 (SHA-pinned actions)\n- endavis/pyproject-template#745, #746 (hermetic test suite)\n- endavis/pyproject-template#747, #771 (commit issue-ref hook, pre-commit owns hook types)\n- endavis/pyproject-template#755, #758 (AGENTS.md trimmed to pointers)\n- endavis/pyproject-template#780, #782, #809, #812 (template version pinning, sync/migrate skills)\n- endavis/pyproject-template#1014 (doc-scan tests honor sync-exclude.toml; pulled forward)\n\nProject-specific:\n- Ran cleanup --setup to shed template-owned tests and setup files\n- Coverage now measures opnsense_openapi + tools/; fail_under 77 (measured 80.02%)\n- mypy scope is src/ tools/; tests/ deferred to #114\n- Recovered the spec path routing docs lost in PR #49 into\n  docs/development/spec-path-routing.md\n- Fixed stale doc references found by the new path/anchor tests\n- tests/ added to pytest pythonpath (tests/ is a package here)\n\nAddresses #113\n\n\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-26T10:14:59Z",
          "tree_id": "85ae0579375ecf997efb263ccc312740dcab5bcb",
          "url": "https://github.com/endavis/opnsense-openapi/commit/4f0c77b184da8a8f370059b3b46669568e0f28ad"
        },
        "date": 1793009739774,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 1547.473036236077,
            "unit": "iter/sec",
            "range": "stddev: 0.0026286674874338493",
            "extra": "mean: 646.2148138182123 usec\nrounds: 1375"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 2580.4049170919516,
            "unit": "iter/sec",
            "range": "stddev: 0.000011382842632674862",
            "extra": "mean: 387.5360775265355 usec\nrounds: 1148"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "582b72dbf9b3ba78ce700f85d8cace9f88c4ac86",
          "message": "chore: synchronize with pyproject-template (step 2 of 2) (merges PR #134, addresses #113)\n\nSyncs template 0b60a90 -> 21a1094 (2026-10-26), completing the sync\nstarted in PR #122.\n\nSyncs the following template improvements:\n- endavis/pyproject-template#977 (implement-issue replaces plan/implement/ghi-finalize)\n- endavis/pyproject-template#973, #979 (shared skills in .agents/skills, doit skills_sync)\n- endavis/pyproject-template#876, #882-#888 (add-dependency, mutation-triage, property-tests,\n  deprecate-api, python-version-bump, security-triage, dead-code-triage, perf-change skills)\n- endavis/pyproject-template#856, #857, #858, #864, #896 (pr --base, pr_merge guards, doit worktree)\n- endavis/pyproject-template#874, #877, #927 (mutmut 3 config, mutation run checks mutants)\n- endavis/pyproject-template#872 (doc frontmatter), #978 (strict docs build in doit check)\n- endavis/pyproject-template#935, #953 (wheel_check before publishing)\n- endavis/pyproject-template#898 (benchmark settings in addopts)\n- endavis/pyproject-template#954, #955 (daily check --continue, independent CI lint steps)\n- endavis/pyproject-template#895-#924 (doit output printed as text, not Rich markup)\n- endavis/pyproject-template#933 (doit install_jq, statusline missing-jq report)\n- endavis/pyproject-template#981, #989 (delegated agents get pre-fetched GitHub data)\n- endavis/pyproject-template#992, #994 (doit release honors commitizen settings)\n- endavis/pyproject-template#997 (review focus areas)\n- endavis/pyproject-template#1010, #1013, #1015, #1024 (dangerous-command hook parser fixes)\n\nProject-specific:\n- Removed the 42 files upstream deleted (old plan/implement chain, moved commands)\n- mutmut test selection lists this project's 18 package-importing tests\n- Coverage gate raised 77 -> 85 (measured 88.14%)\n- Kept mypy scope at src/ tools/ (tests/ deferred to #114)\n- Skipped tests/test_benchmark_settings.py (targets the template's sample benchmark)\n- Added ADR-0001 frontmatter; fixed 2 ruff findings in examples/ now that lint covers it\n\nAddresses #113\n\n\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-26T10:47:45Z",
          "tree_id": "f7c2604b1d51b6a5ddd80b2c043b4d2812e0e812",
          "url": "https://github.com/endavis/opnsense-openapi/commit/582b72dbf9b3ba78ce700f85d8cace9f88c4ac86"
        },
        "date": 1793011708684,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 1776.9951033484606,
            "unit": "iter/sec",
            "range": "stddev: 0.000030419358147278386",
            "extra": "mean: 562.7477521551193 usec\nrounds: 1856"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 2479.7057907789485,
            "unit": "iter/sec",
            "range": "stddev: 0.00003901088347598414",
            "extra": "mean: 403.27364791363846 usec\nrounds: 2684"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ae852915bd8216d2f8787522750a10c09a84ba49",
          "message": "chore: annotate tests and widen mypy to tests/ (merges PR #135, addresses #114)\n\nAnnotate the project's tests so `mypy src/ tools/ tests/` is clean, then\nwiden `doit type_check` and the pre-commit mypy hook to include tests/,\nmatching pyproject-template.\n\n- Add parameter and return annotations to test_cli_comprehensive,\n  test_cli_download, test_openapi_generator_advanced, test_validator and\n  the benchmarks; annotate spec dicts and narrow Optional returns\n  (`root.find`, `parse_controller_file`) with asserts\n- Mark the deliberate MagicMock method replacements with\n  `type: ignore[method-assign]`\n- Remove tests/__init__.py to match the template's layout, so the shared\n  helpers (agent_roster, doc_scan) resolve for mypy; drop the \"tests\"\n  pytest pythonpath workaround added in the sync\n- tools/doit/quality.py and tests/template/test_doit_quality.py match the\n  template again; the strict xfail is removed. The pre-commit hook omits\n  bootstrap.py, which this project shed in cleanup\n\nAddresses #114\n\n\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-26T11:31:22Z",
          "tree_id": "accd733abbbf95225c976783829a28612933246a",
          "url": "https://github.com/endavis/opnsense-openapi/commit/ae852915bd8216d2f8787522750a10c09a84ba49"
        },
        "date": 1793014334001,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 864.7357435404098,
            "unit": "iter/sec",
            "range": "stddev: 0.000027963995773738253",
            "extra": "mean: 1.1564226498904624 msec\nrounds: 914"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1268.1288345500243,
            "unit": "iter/sec",
            "range": "stddev: 0.00005253554373221975",
            "extra": "mean: 788.5634115045058 usec\nrounds: 1356"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "fdc7f6005b87c8b78bdf2899f89825451ed4b31e",
          "message": "chore(deps): bump twine from 6.2.0 to 7.0.0 (merges PR #129)\n\nBumps [twine](https://github.com/pypa/twine) from 6.2.0 to 7.0.0.\n- [Release notes](https://github.com/pypa/twine/releases)\n- [Changelog](https://github.com/pypa/twine/blob/main/docs/changelog.rst)\n- [Commits](https://github.com/pypa/twine/compare/6.2.0...7.0.0)\n\n---\nupdated-dependencies:\n- dependency-name: twine\n  dependency-version: 7.0.0\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-10-26T11:47:09Z",
          "tree_id": "c49c29611be18c61bb3c165f099749b52b0936ba",
          "url": "https://github.com/endavis/opnsense-openapi/commit/fdc7f6005b87c8b78bdf2899f89825451ed4b31e"
        },
        "date": 1793015277850,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 953.4240761508262,
            "unit": "iter/sec",
            "range": "stddev: 0.000022995578179336584",
            "extra": "mean: 1.0488512142856836 msec\nrounds: 994"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1458.5788938054668,
            "unit": "iter/sec",
            "range": "stddev: 0.000015427451205864802",
            "extra": "mean: 685.5988416169772 usec\nrounds: 1509"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "4daf131f532adf18893ba4ab7faeec9e675c90a8",
          "message": "fix: make spec generator output deterministic (merges PR #139, addresses #138)\n\n* fix: make spec generator output deterministic\n\nGenerating the same OPNsense version twice produced byte-different specs:\nOptionField enums were built with `list(set(...))`, whose order follows\nstring hashing and changes every run, and controllers were read in\n`rglob` filesystem order, which differs between machines. Content was\ncorrect; only the ordering varied.\n\n- Iterate controller files in sorted path order\n- De-duplicate enum values with `dict.fromkeys`, keeping the order the\n  options appear in the model XML\n- Tests: parse_directory returns sorted order under a reversed rglob;\n  enum de-duplication keeps first-seen order; generating the same source\n  under PYTHONHASHSEED=1 and =2 yields byte-identical output. All three\n  fail against the previous code.\n\nAddresses #138\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\n* chore: skip generated specs in the codespell pre-commit hook\n\nThe bundled specs carry OPNsense's own model text, typos included\n(e.g. \"Permisssion\"), which the project cannot fix. `doit spell_check`\nalready skips src/opnsense_openapi/specs and generated via\n[tool.codespell] in pyproject.toml; the pre-commit hook passes files\nexplicitly and ignored that skip. Exclude the same paths in the hook.\n\nAddresses #138\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\n* fix: end generated specs with a trailing newline\n\nThe generator wrote the spec with `json.dump` and no final newline, so the\nend-of-file-fixer hook rewrote every committed spec and the committed\nbytes could never match the generator's output. Write a newline after the\nJSON so the two agree and the hook passes.\n\nTest: the generated spec ends with exactly one newline.\n\nAddresses #138\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\n* chore: regenerate committed specs in canonical order\n\nRegenerate all 56 bundled specs (24.1 through 26.1.6) with the\ndeterministic generator, so a future regeneration produces no diff\nunless the API actually changed.\n\nReordering plus the trailing newline only: each regenerated spec was\nverified equal to the committed one with every list and dict sorted\nbefore it replaced it, and a fresh 26.1.6 generated under a different\nPYTHONHASHSEED is byte-identical to the committed file.\n\nAddresses #138\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\n* fix: write specs with LF line endings on every platform\n\nThe generator opened the spec in text mode, which writes CRLF on Windows,\nso a spec generated there differed byte-for-byte from one generated on\nLinux or macOS. Open with newline=\"\\n\". The committed specs were\ngenerated on Linux and are already LF.\n\nCaught by test_generated_spec_ends_with_a_single_newline on the Windows\nCI runners; the test now also asserts there is no CRLF anywhere.\n\nAddresses #138\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\n---------\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-26T12:24:26Z",
          "tree_id": "e491f9dac95df629ddecb52167b992298a84fc41",
          "url": "https://github.com/endavis/opnsense-openapi/commit/4daf131f532adf18893ba4ab7faeec9e675c90a8"
        },
        "date": 1793017518996,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 879.4938516361735,
            "unit": "iter/sec",
            "range": "stddev: 0.000017619654844073368",
            "extra": "mean: 1.137017613186996 msec\nrounds: 910"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1316.2592598149874,
            "unit": "iter/sec",
            "range": "stddev: 0.00003451700026318664",
            "extra": "mean: 759.7287483778534 usec\nrounds: 1387"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "f7147b8d1ecddccf758ff55b1ba664528be61021",
          "message": "feat: add specs for OPNsense 26.1.7 through 26.1.11 (merges PR #140, addresses #136)\n\n* chore: exempt bundled specs from the large-file pre-commit hook\n\ncheck-added-large-files rejects every new spec: each is ~1.3 MB against\nthe hook's 500 KB default. The specs are generated data that compress\n~30x in git and the wheel. Exclude src/opnsense_openapi/specs/ using the\nconfig's own placeholder for generated directories; the 500 KB guard\nstill applies everywhere else.\n\nAddresses #136\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\n* feat: add specs for OPNsense 26.1.7 through 26.1.11\n\nGenerate the five 26.1 patch releases missing since 26.1.6 with the\ndeterministic generator (#138). Users on these versions previously fell\nback to the 26.1.6 spec.\n\nEach spec was generated twice under different PYTHONHASHSEED values\n(byte-identical), and every path was checked against that version's\nOPNsense source with the spec path routing lint: 738-743 paths per\nversion, none unresolved.\n\nAddresses #136\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\n---------\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-26T12:47:32Z",
          "tree_id": "ae2fa53fc71fbeeb042e9ee30a235ee14799d86f",
          "url": "https://github.com/endavis/opnsense-openapi/commit/f7147b8d1ecddccf758ff55b1ba664528be61021"
        },
        "date": 1793018898855,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 1223.099428521953,
            "unit": "iter/sec",
            "range": "stddev: 0.000038841074938435736",
            "extra": "mean: 817.5950185901435 usec\nrounds: 1291"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1835.8194020776455,
            "unit": "iter/sec",
            "range": "stddev: 0.00003113401009678164",
            "extra": "mean: 544.7158902821668 usec\nrounds: 1914"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "c549e656b601533e07806b36efdf0e92a87f4215",
          "message": "feat: add specs for OPNsense 26.7 through 26.7.7 (merges PR #141, addresses #137)\n\nBundle specs for the eight stable 26.7 releases. With no 26.7 spec,\nfloor matching (which stays within major.minor) found nothing and\n`find_best_matching_spec(\"26.7.x\")` raised FileNotFoundError, so users\non the current OPNsense series got an error rather than a client.\n\nEach spec was generated twice under different PYTHONHASHSEED values\n(byte-identical), and every path was checked against that version's\nOPNsense source with the spec path routing lint: 756-763 paths per\nversion, none unresolved. The generator needed no changes for the new\nseries. Pre-release tags (26.7.a/.b/.r/.r1/.r2) are deliberately omitted.\n\nAddresses #137\n\n\nClaude-Session: https://claude.ai/code/session_01Kkq89c2Xe2tWGtfzY1S3Xx\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-26T12:58:44Z",
          "tree_id": "c849f1486135e68401d318427dd43b16b314bb40",
          "url": "https://github.com/endavis/opnsense-openapi/commit/c549e656b601533e07806b36efdf0e92a87f4215"
        },
        "date": 1793019567820,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 1694.2930446492635,
            "unit": "iter/sec",
            "range": "stddev: 0.00007228092295011203",
            "extra": "mean: 590.216670698197 usec\nrounds: 1819"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 2445.403049318644,
            "unit": "iter/sec",
            "range": "stddev: 0.000022235398732218704",
            "extra": "mean: 408.9305443037814 usec\nrounds: 2528"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "efa921a8d6252794c557c03e5fb369b40fc81f87",
          "message": "fix: bump msgpack to 1.2.4 to resolve CVE-2026-114613 (merges PR #143, addresses #142)\n\nmsgpack is a dev-only transitive dependency (security extra ->\npip-audit[filecache] -> cachecontrol -> msgpack). 1.2.1 failed the\ndoit check audit task. Lockfile-only change.\n\nAddresses #142\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbUsz7CB9xFgXahtTj\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-28T08:15:04Z",
          "tree_id": "4b1a289deb6828f186ee1f32fdc5b4cef9b83cc4",
          "url": "https://github.com/endavis/opnsense-openapi/commit/efa921a8d6252794c557c03e5fb369b40fc81f87"
        },
        "date": 1793175351137,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 841.1909986161153,
            "unit": "iter/sec",
            "range": "stddev: 0.000023370833290171624",
            "extra": "mean: 1.188790657110156 msec\nrounds: 872"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1301.2747551360826,
            "unit": "iter/sec",
            "range": "stddev: 0.00002189528946435978",
            "extra": "mean: 768.4772151715366 usec\nrounds: 1371"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0eacd2515b2fbdf971e64bbf16d950187e9e4e46",
          "message": "chore: synchronize with pyproject-template (merges PR #145, addresses #144)\n\nSyncs template 21a1094 -> 556e130 with the following improvements:\n- endavis/pyproject-template#1028, #1029 (drift-check ref pinning, single API request helper)\n- endavis/pyproject-template#1030, #1039, #1047, #1049, #1050, #1054 (dangerous-command hook fixes)\n- endavis/pyproject-template#1032 (\"this project\" wording in shipped docs)\n- endavis/pyproject-template#1038 (remove Claude hooks redundant with native features)\n- endavis/pyproject-template#1044 (drop post-checkout/post-merge hooks; add env_check)\n- endavis/pyproject-template#1045 (labels sync helper, repo settings fixes)\n- endavis/pyproject-template#1046 (Claude 5.5 model pins)\n- endavis/pyproject-template#1053 (implement-issue approval wording)\n\nAddresses #144\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbhT3XRBEkF9PkHYzL\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-28T08:48:59Z",
          "tree_id": "631305059c8b8e57150a4a7af8e3114bbb76ff7a",
          "url": "https://github.com/endavis/opnsense-openapi/commit/0eacd2515b2fbdf971e64bbf16d950187e9e4e46"
        },
        "date": 1793177384947,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 1028.463288097185,
            "unit": "iter/sec",
            "range": "stddev: 0.00010005784194022539",
            "extra": "mean: 972.3244490818465 usec\nrounds: 1198"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1924.600680355408,
            "unit": "iter/sec",
            "range": "stddev: 0.000051530614794590396",
            "extra": "mean: 519.5883022421743 usec\nrounds: 2230"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8a237c1c7d50e44d3051a28aa72ca08c8654f49e",
          "message": "chore: synchronize with pyproject-template (merges PR #147, addresses #146)\n\nSyncs template 556e130 -> 2fafe38 with the following improvements:\n- endavis/pyproject-template#1057 (block shell-expanded write targets and git replacement of .envrc.local.example)\n- endavis/pyproject-template#1058 (AI agents commit with git commit, not doit commit)\n\nAddresses #146\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbhT3XRBEkF9PkHYzL\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-28T10:58:09Z",
          "tree_id": "779351daf5469cf6117a7a99d207e0f088f8adca",
          "url": "https://github.com/endavis/opnsense-openapi/commit/8a237c1c7d50e44d3051a28aa72ca08c8654f49e"
        },
        "date": 1793185139820,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 845.1259098214618,
            "unit": "iter/sec",
            "range": "stddev: 0.000026150714807016524",
            "extra": "mean: 1.1832556408207344 msec\nrounds: 877"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1290.22431087196,
            "unit": "iter/sec",
            "range": "stddev: 0.000056984830133612426",
            "extra": "mean: 775.05902777803 usec\nrounds: 1368"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ec18141d6508a74049207e5666de1eb29182b902",
          "message": "chore: synchronize with pyproject-template 4cadf97 (merges PR #149, addresses #148)\n\nSyncs template 2fafe38 -> 4cadf97 with the following improvements:\n- endavis/pyproject-template#1060 (template sync pins the target SHA in issue and PR titles)\n- endavis/pyproject-template#1063 (add merge-pr skill for merging green PRs and closing addressed issues)\n- endavis/pyproject-template#1064 (close glob-source, sed operand, broad pathspec and dd of= gaps in the env-file write guard)\n- endavis/pyproject-template#1068 (file unfixed security review findings as private draft advisories)\n\nAddresses #148\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1seVbVAH6YsDNzT7nDR\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-10-28T15:47:03Z",
          "tree_id": "0ff30ce79ee1fe1710c8e6c136b4a8335eecd65c",
          "url": "https://github.com/endavis/opnsense-openapi/commit/ec18141d6508a74049207e5666de1eb29182b902"
        },
        "date": 1793202469702,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 1029.6499822186809,
            "unit": "iter/sec",
            "range": "stddev: 0.0022117156340679925",
            "extra": "mean: 971.2038238909194 usec\nrounds: 1465"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 2138.2374229813677,
            "unit": "iter/sec",
            "range": "stddev: 0.00011483664492205114",
            "extra": "mean: 467.6749126416884 usec\nrounds: 2381"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3653e92d3a90a99317ab6189853da5654c48f723",
          "message": "chore: raise mkdocstrings floor to 1.0.7 for pymdown-extensions 12 (merges PR #157, addresses #156)\n\npymdown-extensions 12.2 made `md` a required argument to Highlight, which\nbreaks the docs build on mkdocstrings < 1.0.7 (mkdocstrings/mkdocstrings#829).\nRaise the floor and upgrade the lock from 1.0.4 to 1.0.8 so dependabot PR #152\ncan land.\n\nAddresses #156\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sfWx85f6NyVCdqqGwZ\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-02T17:30:24Z",
          "tree_id": "8bb2409c06a53b02f5ebde2b86ab8ba15e19250b",
          "url": "https://github.com/endavis/opnsense-openapi/commit/3653e92d3a90a99317ab6189853da5654c48f723"
        },
        "date": 1793640670906,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 723.2593912896023,
            "unit": "iter/sec",
            "range": "stddev: 0.0005604603009359763",
            "extra": "mean: 1.382629817245729 msec\nrounds: 777"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1253.6119694871222,
            "unit": "iter/sec",
            "range": "stddev: 0.00002014197031900425",
            "extra": "mean: 797.6949999999761 usec\nrounds: 1320"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "85c0da9e955335ed5a99c5d3ea6b67279ee7ab93",
          "message": "chore(deps): bump pymdown-extensions from 11.0.1 to 12.3 (merges PR #152)\n\nBumps [pymdown-extensions](https://github.com/facelessuser/pymdown-extensions) from 11.0.1 to 12.3.\n- [Release notes](https://github.com/facelessuser/pymdown-extensions/releases)\n- [Commits](https://github.com/facelessuser/pymdown-extensions/compare/11.0.1...12.3)\n\n---\nupdated-dependencies:\n- dependency-name: pymdown-extensions\n  dependency-version: '12.3'\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-11-02T17:55:52Z",
          "tree_id": "1f97f3c647dbc7de305746184bca1a81fcd35788",
          "url": "https://github.com/endavis/opnsense-openapi/commit/85c0da9e955335ed5a99c5d3ea6b67279ee7ab93"
        },
        "date": 1793642199808,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 797.7274213735947,
            "unit": "iter/sec",
            "range": "stddev: 0.0000627868665595367",
            "extra": "mean: 1.2535610199761156 msec\nrounds: 851"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1397.077745443576,
            "unit": "iter/sec",
            "range": "stddev: 0.00001547391332458051",
            "extra": "mean: 715.7797790863079 usec\nrounds: 1444"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "28f9b0f614e2dc11340c1a8be900e8b4fe183888",
          "message": "release: v0.6.0 (merges PR #158)\n\nchore: update changelog for v0.6.0",
          "timestamp": "2026-11-04T14:19:52Z",
          "tree_id": "057fa255032fad0109fa561c040b32e1f7afd49b",
          "url": "https://github.com/endavis/opnsense-openapi/commit/28f9b0f614e2dc11340c1a8be900e8b4fe183888"
        },
        "date": 1793802043114,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 711.343163649609,
            "unit": "iter/sec",
            "range": "stddev: 0.0006303245841882245",
            "extra": "mean: 1.40579125673945 msec\nrounds: 779"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1251.622844198818,
            "unit": "iter/sec",
            "range": "stddev: 0.000035709479130861925",
            "extra": "mean: 798.9627263795385 usec\nrounds: 1323"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3255cdc09557cd42fd5f284518ce6a6eea3280f4",
          "message": "chore: synchronize with pyproject-template 71ff6cb (merges PR #164, addresses #163)\n\nSyncs the following template improvements (4cadf97...71ff6cb):\n- endavis/pyproject-template#1191 (run macOS only on releases, the full-matrix label and a nightly run)\n- endavis/pyproject-template#1080 (keep doit task failure output short)\n- endavis/pyproject-template#1072, #1073, #1187 (bare doit and doit state database fixes)\n- endavis/pyproject-template#1074 (bootstrap.py --sync --yes)\n- endavis/pyproject-template#1077, #1082 (implement-planner and implement-worker agents)\n- endavis/pyproject-template#1083, #1085 (nosec ID list ends before the reason; drop no-op nosec)\n- endavis/pyproject-template#1087, #1152 (session-start template update notice)\n- endavis/pyproject-template#1092 (development-tooling advisory track)\n- endavis/pyproject-template#1096 (uv uses its shared default cache)\n- endavis/pyproject-template#1098, #1126, #1129, #1135, #1147, #1169, #1170, #1173 (implement-issue in a per-issue worktree and plan/coder changes)\n- endavis/pyproject-template#1101 (doit issue --upstream and report-template-bug)\n- endavis/pyproject-template#1127, #1140, #1144, #1166 (implement-issues)\n- endavis/pyproject-template#1153, #1154 (per-user agent roles config)\n- endavis/pyproject-template#1100 to #1148 (dangerous-command hook parsing fixes)\n- endavis/pyproject-template#1171, #1195 (doc pointer anchors, install_check_or_skip)\n\nProject-side changes the sync required:\n- Raise dev and build dependency floors to the template's values; uv.lock\n  specifiers regenerated (no resolved version changes)\n- Rewrite ten `# nosec <ID> - reason` comments to `# nosec <ID>  # reason`\n  (template #1083 convention)\n- Add tests/template/test_utils.py to sync-exclude.toml: it is template-owned\n  and shed here, and adopted ADR-9017 names it\n- Record sync point 71ff6cb in .config/pyproject_template/settings.toml\n\nAddresses #163\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scN6V62Aso7bAGXpHF\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-04T15:40:33Z",
          "tree_id": "9250508a23ce452f0d71e7d6b8c8098e023cbc62",
          "url": "https://github.com/endavis/opnsense-openapi/commit/3255cdc09557cd42fd5f284518ce6a6eea3280f4"
        },
        "date": 1793806886236,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 1223.499502662538,
            "unit": "iter/sec",
            "range": "stddev: 0.000729631738351336",
            "extra": "mean: 817.3276718329955 usec\nrounds: 1484"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 2324.087978967781,
            "unit": "iter/sec",
            "range": "stddev: 0.000009717899489640566",
            "extra": "mean: 430.2763101266671 usec\nrounds: 2370"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "f6fcf15e5cb8280ab557a2902d74dcda98f3b149",
          "message": "feat: add connection-free endpoint lookup and spec coverage helpers (merges PR #162, addresses #159)\n\nAdd opnsense_openapi.endpoints with endpoint_exists() and\nlist_spec_endpoints(), which check paths and methods against the bundled\nspecs without a client or box. Paths accept an optional /api/ prefix and\nmatch templated {param} segments; each spec is parsed once per process.\n\nAdd newest_spec_version() and is_version_covered() to specs, so callers\ncan detect a box newer than the bundled specs instead of silently using\nthe floor spec.\n\nAddresses #159\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scN6V62Aso7bAGXpHF\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-04T15:44:18Z",
          "tree_id": "726257b74dca553ddd838026da3785d7d514457c",
          "url": "https://github.com/endavis/opnsense-openapi/commit/f6fcf15e5cb8280ab557a2902d74dcda98f3b149"
        },
        "date": 1793807101651,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 717.8232344416255,
            "unit": "iter/sec",
            "range": "stddev: 0.0004642992033003212",
            "extra": "mean: 1.3931006298199191 msec\nrounds: 778"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1265.1486467802258,
            "unit": "iter/sec",
            "range": "stddev: 0.00004649299060973752",
            "extra": "mean: 790.4209537313872 usec\nrounds: 1340"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2820866a7b19c284130a3bb1185b466a9e994fa1",
          "message": "feat: add spec diff command between opnsense versions (merges PR #165, addresses #160)\n\nAdd diff_specs()/SpecDiff and `opnsense-openapi diff <from> <to>` with\n--format json and --module. Versions resolve like the #159 helpers.\nEndpoint `changed` reporting is left for a follow-up.\n\nAddresses #160\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdwWRis578QLuZEHVi\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-04T16:51:36Z",
          "tree_id": "3058e96d41eec4310e24c77af1156b5dde6bba28",
          "url": "https://github.com/endavis/opnsense-openapi/commit/2820866a7b19c284130a3bb1185b466a9e994fa1"
        },
        "date": 1793811161292,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 779.8723091333305,
            "unit": "iter/sec",
            "range": "stddev: 0.00024393840272766206",
            "extra": "mean: 1.2822611962095394 msec\nrounds: 897"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1682.7893711181716,
            "unit": "iter/sec",
            "range": "stddev: 0.000013234708598085916",
            "extra": "mean: 594.2514358380603 usec\nrounds: 1730"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a6eb9d53b53719221fd991161daac50bb4f5283b",
          "message": "feat: add opt-in strict endpoint validation to OPNsenseClient (merges PR #166, addresses #161)\n\nAdd validate_endpoints (default False). When enabled, get() and post()\ncheck the endpoint and method against the box's resolved spec before\nsending, raising UnknownEndpointError (an APIResponseError subclass)\nwith the endpoint, method, version, spec file and close-match\nsuggestions. A version newer than every bundled spec warns once and\nvalidates against the highest spec at or below it.\n\nAddresses #161\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdwWRis578QLuZEHVi\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-04T17:06:33Z",
          "tree_id": "67c84a723c7f4ee9aa32216b42b50271bfebe390",
          "url": "https://github.com/endavis/opnsense-openapi/commit/a6eb9d53b53719221fd991161daac50bb4f5283b"
        },
        "date": 1793812049653,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 444.7475633705764,
            "unit": "iter/sec",
            "range": "stddev: 0.008660309144173128",
            "extra": "mean: 2.248466506306121 msec\nrounds: 1110"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1773.3320857783704,
            "unit": "iter/sec",
            "range": "stddev: 0.00003820265215368369",
            "extra": "mean: 563.9101711516538 usec\nrounds: 1858"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3f8e36ef8c7c4069da34ad8d2288b66880796375",
          "message": "release: v0.7.0 (merges PR #167)\n\n* chore: update changelog for v0.7.0\n\n* chore: title v0.7.0 changelog section with its version\n\ncz changelog --incremental ran before the v0.7.0 tag existed and without\n--unreleased-version, so the new entries landed under \"## Unreleased\".\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdwWRis578QLuZEHVi\n\n---------\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-04T17:46:53Z",
          "tree_id": "d15c10692464d4d94932ca925e695fbace2c9570",
          "url": "https://github.com/endavis/opnsense-openapi/commit/3f8e36ef8c7c4069da34ad8d2288b66880796375"
        },
        "date": 1793814516355,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 721.9763589975283,
            "unit": "iter/sec",
            "range": "stddev: 0.00029801511462322806",
            "extra": "mean: 1.3850869042145788 msec\nrounds: 783"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1179.9737975876553,
            "unit": "iter/sec",
            "range": "stddev: 0.0000814424770312374",
            "extra": "mean: 847.4764457010871 usec\nrounds: 1326"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b86602b20a745956c8b7404cd621621b2b073492",
          "message": "fix: derive spec path parameters from controller action signatures (merges PR #169, addresses #168)\n\nThe generator decided whether a path took a parameter with a verb/noun\nheuristic on the action name and only ever emitted {uuid}. Most actions\nthat take PHP parameters, such as installAction($pkg_name), got no path\nsegment at all, so endpoint_exists and strict mode rejected valid calls.\n\n- ControllerParser records the trailing PHP-defaulted parameters in a\n  new ApiEndpoint.optional_parameters field, and parses signatures with\n  one regex instead of splitting on commas.\n- The generator emits one /{name} segment per signature parameter and\n  one path per valid prefix length, so a defaulted parameter also keeps\n  the bare path. The name heuristic is removed.\n- All 69 bundled specs are regenerated; only paths and info.description\n  change.\n- New tests compare parsed signatures with the generated paths, and\n  fixtures built on the old heuristic are updated.\n\nAddresses #168\n\nBREAKING CHANGE: generated-client function names follow the new\noperationIds. The full-signature path keeps the existing operationId and\neach shorter variant gets a _p<k> suffix. A no-argument call to an action\nthat used to be bare but has a defaulted parameter, for example\nrouting_settings_get_gateway(), is now routing_settings_get_gateway_p0().\nRegenerate clients from the new specs and rename such calls.\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1seRPitzi3fUnFhzJGo\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-04T19:11:45Z",
          "tree_id": "711f7e212f7aea547750ece35f4a6b157f859e13",
          "url": "https://github.com/endavis/opnsense-openapi/commit/b86602b20a745956c8b7404cd621621b2b073492"
        },
        "date": 1793819562764,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 273.76250481358124,
            "unit": "iter/sec",
            "range": "stddev: 0.020608831994623572",
            "extra": "mean: 3.652801177725016 msec\nrounds: 844"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1702.4051803577395,
            "unit": "iter/sec",
            "range": "stddev: 0.000021385330411439954",
            "extra": "mean: 587.4042275822154 usec\nrounds: 1762"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "6be1ecbf2593f11a99fd8f21f671029bc2614576",
          "message": "release: v0.8.0 (merges PR #170)\n\n* chore: update changelog for v0.8.0\n\n* chore: title v0.8.0 changelog section with its version",
          "timestamp": "2026-11-04T19:18:54Z",
          "tree_id": "91e68cd6c2129644c47e12f49b9350e0f14ab840",
          "url": "https://github.com/endavis/opnsense-openapi/commit/6be1ecbf2593f11a99fd8f21f671029bc2614576"
        },
        "date": 1793819982785,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 556.2526901145837,
            "unit": "iter/sec",
            "range": "stddev: 0.0004406298041801815",
            "extra": "mean: 1.7977441148086992 msec\nrounds: 601"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1107.6536888314176,
            "unit": "iter/sec",
            "range": "stddev: 0.00007304301097437223",
            "extra": "mean: 902.8092535447672 usec\nrounds: 1199"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3b41c86640f38dac5434b2214951ffb870af5303",
          "message": "fix: resolve controller inheritance so specs include inherited actions (merges PR #174, addresses #171)\n\nControllerParser read each Api controller file on its own and only\naccepted parents named Api...ControllerBase or Api...Controller. So\nconcrete controllers never got the actions they inherit (model get/set,\nservice start/stop/restart/reconfigure/status). The subclasses of\nFilterBaseController and Kea LeasesController were dropped, and those\ntwo abstract classes were emitted as routable controllers.\n\n- parse_directory now indexes every class under the controllers root,\n  OPNsense/Base included. It then emits each concrete Api controller\n  with the actions merged from its extends chain: own actions first,\n  then ancestors nearest first, so a subclass override keeps its\n  signature. Model properties come from the nearest class that\n  declares them.\n- A parent name resolves as an FQN, through a use import, in the same\n  namespace, or in OPNsense\\Base. A parent that cannot be found is\n  logged once and the chain stops there; OPNsense\\Mvc\\Controller ends\n  it silently. A guard stops on an extends cycle.\n- Abstract classes are never emitted. ApiController gains defaulted\n  is_abstract and namespace fields.\n- The bundled 26.7.7 spec is regenerated: 242 paths added and 7\n  removed, all under firewall/filter_base and kea/leases. The other 68\n  specs are regenerated in #173.\n- New tests: synthetic-tree parser tests, an end-to-end generator test,\n  and a source-backed test comparing parsed chains with an independent\n  read of the source.\n\nAddresses #171\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scc2tJ4AN9K3GLZzgf\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-05T10:13:35Z",
          "tree_id": "0716d9dcc362a7908c3531665fbd6d0222e376f2",
          "url": "https://github.com/endavis/opnsense-openapi/commit/3b41c86640f38dac5434b2214951ffb870af5303"
        },
        "date": 1793873668131,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 968.6283435506377,
            "unit": "iter/sec",
            "range": "stddev: 0.0000552859928575084",
            "extra": "mean: 1.0323877126435979 msec\nrounds: 1044"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1761.002190055841,
            "unit": "iter/sec",
            "range": "stddev: 0.000014491695186980805",
            "extra": "mean: 567.8584647122387 usec\nrounds: 1842"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "55a20ed9f7090ada4dbf7c4b03c0440b34d55aea",
          "message": "fix: list ungated search and find actions for GET as well as POST (merges PR #175, addresses #172)\n\nControllerParser chose an action's HTTP method from its name alone, and\nsearch and find actions fell through to POST. OPNsense serves them over\nGET too: UIModelGrid and searchBase read their parameters with\n$request->get() and do not check isPost().\n\n- ApiEndpoint gains a defaulted methods field. For actions whose names\n  start with search or find, the parser reads the brace-matched action\n  body: if it calls isPost( the action is POST-only, otherwise it is\n  GET+POST. Other actions keep the name-based method.\n- An inherited action carries the result from its declaring class's\n  body, and an override's own body takes precedence.\n- The generator emits one operation per method on the same path. The\n  primary operation keeps its operationId; each extra one is suffixed\n  with _<method>, for example Firewall_Alias_searchItem_get, so no\n  existing generated-client function is renamed.\n- Tests cover body extraction (nested braces, isPost in a neighbouring\n  method, abstract methods), inheritance, generator output for every\n  _p<n> path, and operationId uniqueness from PHP to spec JSON.\n\nThe bundled specs are regenerated in #173.\n\nAddresses #172\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scc2tJ4AN9K3GLZzgf\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-05T10:27:52Z",
          "tree_id": "2ce962fcae9ae90da0f3b13e49abc91aa2a839bc",
          "url": "https://github.com/endavis/opnsense-openapi/commit/55a20ed9f7090ada4dbf7c4b03c0440b34d55aea"
        },
        "date": 1793874538334,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 537.9930866457212,
            "unit": "iter/sec",
            "range": "stddev: 0.00032763711246562116",
            "extra": "mean: 1.8587599447323742 msec\nrounds: 579"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 827.1297184652201,
            "unit": "iter/sec",
            "range": "stddev: 0.00003866755613160803",
            "extra": "mean: 1.2090002059840739 msec\nrounds: 869"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ce1f3965e1d0463b20be0ee0166190a1c8dd1fc0",
          "message": "release: v0.8.1 (merges PR #177)\n\nchore: update changelog for v0.8.1",
          "timestamp": "2026-11-05T10:55:58Z",
          "tree_id": "39adfa1a9b037d42d875ff2f2a0c4af2443adeea",
          "url": "https://github.com/endavis/opnsense-openapi/commit/ce1f3965e1d0463b20be0ee0166190a1c8dd1fc0"
        },
        "date": 1793876202942,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 543.618893746824,
            "unit": "iter/sec",
            "range": "stddev: 0.00019640533008309917",
            "extra": "mean: 1.8395239965035568 msec\nrounds: 572"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 834.7157240527672,
            "unit": "iter/sec",
            "range": "stddev: 0.00004306980599809416",
            "extra": "mean: 1.1980126541102323 msec\nrounds: 876"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "c48266e8c42d9aef7a2f86a7264abe6a166a4cf7",
          "message": "feat: generate matrix tests the latest point release of every series (merges PR #179, addresses #178)\n\nThe generate-matrix workflow no longer hardcodes its versions. A setup job\nruns tools/generate_matrix_versions.py, which calls the new\nspecs.latest_spec_per_series() and prints the highest bundled point\nrelease of each YY.M series as JSON. The generate job reads that list\nthrough fromJSON.\n\nAddresses #178\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scna8aKPPb8dvMsL8s\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-05T12:51:53Z",
          "tree_id": "652d0a7e8944d69a6740012549f7716f02b742c4",
          "url": "https://github.com/endavis/opnsense-openapi/commit/c48266e8c42d9aef7a2f86a7264abe6a166a4cf7"
        },
        "date": 1793883169035,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 530.5188123032777,
            "unit": "iter/sec",
            "range": "stddev: 0.00033638734604926314",
            "extra": "mean: 1.8849472946273909 msec\nrounds: 577"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 844.3629671101854,
            "unit": "iter/sec",
            "range": "stddev: 0.00002597016399198288",
            "extra": "mean: 1.1843247974534923 msec\nrounds: 864"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "462e23e8961651c1a8bbcd94e12f54895363a239",
          "message": "chore(deps): bump pymdown-extensions from 12.3 to 13.0 (merges PR #189)\n\nBumps [pymdown-extensions](https://github.com/facelessuser/pymdown-extensions) from 12.3 to 13.0.\n- [Release notes](https://github.com/facelessuser/pymdown-extensions/releases)\n- [Commits](https://github.com/facelessuser/pymdown-extensions/compare/12.3...13.0)\n\n---\nupdated-dependencies:\n- dependency-name: pymdown-extensions\n  dependency-version: '13.0'\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-11-16T10:38:51Z",
          "tree_id": "2943a934a630a08c2042699f7c8ac88d5e899976",
          "url": "https://github.com/endavis/opnsense-openapi/commit/462e23e8961651c1a8bbcd94e12f54895363a239"
        },
        "date": 1794825580102,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 645.6778771427931,
            "unit": "iter/sec",
            "range": "stddev: 0.0012922791160893594",
            "extra": "mean: 1.54875989312988 msec\nrounds: 786"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1195.1703365257329,
            "unit": "iter/sec",
            "range": "stddev: 0.000023568868783132185",
            "extra": "mean: 836.7008194889795 usec\nrounds: 1252"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "aae7343790d5797ff394aac4b34129b3c2054411",
          "message": "chore(deps): bump cyclonedx-bom from 7.6.0 to 8.0.1 (merges PR #192)\n\nBumps [cyclonedx-bom](https://github.com/CycloneDX/cyclonedx-python) from 7.6.0 to 8.0.1.\n- [Release notes](https://github.com/CycloneDX/cyclonedx-python/releases)\n- [Changelog](https://github.com/CycloneDX/cyclonedx-python/blob/main/CHANGELOG.md)\n- [Commits](https://github.com/CycloneDX/cyclonedx-python/compare/v7.6.0...v8.0.1)\n\n---\nupdated-dependencies:\n- dependency-name: cyclonedx-bom\n  dependency-version: 8.0.1\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-11-16T10:42:52Z",
          "tree_id": "bb2565b68046eee1db7d0df17e5a4a13d7578f58",
          "url": "https://github.com/endavis/opnsense-openapi/commit/aae7343790d5797ff394aac4b34129b3c2054411"
        },
        "date": 1794825819795,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 516.7092065606861,
            "unit": "iter/sec",
            "range": "stddev: 0.00043590446262427",
            "extra": "mean: 1.9353245254834701 msec\nrounds: 569"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 833.418843363568,
            "unit": "iter/sec",
            "range": "stddev: 0.00002472124979936336",
            "extra": "mean: 1.1998768781902418 msec\nrounds: 862"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "f0fc54bc87848fe149a4991f100ac7ed4864c036",
          "message": "chore(deps): bump cyclonedx-bom from 8.0.1 to 9.0.0 (merges PR #209)\n\nBumps [cyclonedx-bom](https://github.com/CycloneDX/cyclonedx-python) from 8.0.1 to 9.0.0.\n- [Release notes](https://github.com/CycloneDX/cyclonedx-python/releases)\n- [Changelog](https://github.com/CycloneDX/cyclonedx-python/blob/main/CHANGELOG.md)\n- [Commits](https://github.com/CycloneDX/cyclonedx-python/compare/v8.0.1...v9.0.0)\n\n---\nupdated-dependencies:\n- dependency-name: cyclonedx-bom\n  dependency-version: 9.0.0\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-11-30T11:23:39Z",
          "tree_id": "872b42657adb39c0a5300547604d2d4d81e417c4",
          "url": "https://github.com/endavis/opnsense-openapi/commit/f0fc54bc87848fe149a4991f100ac7ed4864c036"
        },
        "date": 1796037860039,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 513.9193823993983,
            "unit": "iter/sec",
            "range": "stddev: 0.004687676610696331",
            "extra": "mean: 1.9458304828496207 msec\nrounds: 758"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1194.662017223589,
            "unit": "iter/sec",
            "range": "stddev: 0.000057216468191913884",
            "extra": "mean: 837.0568291139061 usec\nrounds: 1264"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b7c330081e02669b53ea2f62661748897ee45e4f",
          "message": "chore: synchronize with pyproject-template c414996 (merges PR #214, addresses #213)\n\n* chore: synchronize with pyproject-template affb737\n\nSyncs the following template improvements (71ff6cb...affb737):\n- endavis/pyproject-template#1229 (conventional type prefix on doit issue titles; feat/fix types)\n- endavis/pyproject-template#1216 (reject closing keywords in commit messages)\n- endavis/pyproject-template#1218 (Codecov upload opt-in via CODECOV_ENABLED, OIDC)\n- endavis/pyproject-template#1260 (coverage in its own CI job)\n- endavis/pyproject-template#1261, #1266 (pin uv to setup-python's Python; setup-uv cache)\n- endavis/pyproject-template#1288, #1293 (.gitattributes LF; Windows doit steps on default git)\n- endavis/pyproject-template#1292 (isolate test git fixtures from global git config)\n- endavis/pyproject-template#1241, #1249 (nosec/noqa reasons; anchored bandit exclude_dirs)\n- endavis/pyproject-template#1238 (ADR-9031 rebuildable names for pr_merge worktree removal)\n- endavis/pyproject-template#1242 (shared pre-commit hook cache)\n- endavis/pyproject-template#1285 (portable-tests rule)\n- endavis/pyproject-template#1321, #1323, #1329, #1330 (CI durations, JUnit summary, ci-triage skill, doit ci_timings)\n- endavis/pyproject-template#1196 to #1337 (doit, hook, ADR and doc fixes)\n\nProject-side changes the sync required:\n- Raise dev and build dependency floors to the template's values, including\n  cyclonedx-bom 9; uv.lock regenerated\n- Move the OPNsense source download into a new opnsense-source CI job (no\n  setup-uv, keeps its actions/cache) that hands it to the coverage job as an\n  artifact; ci-complete checks the new job; ci-cd-testing.md lists it\n- Carry a local assertion in tests/test_ci_workflow.py for coverage's extra\n  need and add the file to sync-exclude.toml until\n  endavis/pyproject-template#1339 is fixed\n- Enable setup-uv's cache in generate-matrix.yml\n- Remove two nosec comments bandit never reads from\n  tests/test_openapi_generator.py\n- Delete the stale tools/pyproject_template/migrate_existing_project.py\n- Remove the template placeholder block from CHANGELOG.md\n- Record sync point affb737 in .config/pyproject_template/settings.toml\n\nAddresses #213\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sesdJ454hHey7HADWJ\n\n* fix: let doit cleanup remove read-only files on Windows\n\nThe Windows CI leg now runs `doit cleanup` after the tests (template #1293).\nThe tests leave a shallow OPNsense git clone in tmp/opnsense_source, and git\nwrites its pack files read-only, which Windows refuses to delete, so the step\nfailed with WinError 5.\n\nLocal stopgap for endavis/pyproject-template#1342: every removal in\ntask_cleanup goes through _remove_tree/_remove_file, which clear the\nread-only bit and retry once on PermissionError. Tests simulate Windows'\nunlink refusal and fail without the change. Drop both once the template\nfix is synced.\n\nAddresses #213\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sesdJ454hHey7HADWJ\n\n* chore: synchronize with pyproject-template c414996\n\nSyncs the following template improvements (affb737...c414996):\n- endavis/pyproject-template#1343, #1344 (doit test sizes xdist workers from usable CPUs and divides them among live runs; ADR-9032)\n- endavis/pyproject-template#1342 (doit cleanup removes read-only files on Windows)\n- endavis/pyproject-template#1339 (the coverage job may need jobs besides setup)\n- endavis/pyproject-template#1340 (doit ci_timings handles a malformed JUnit artifact)\n- endavis/pyproject-template#1341 (template-sync: minor dependency bumps in the sync, major ones through Dependabot)\n\nProject-side changes the sync required:\n- Replace the local cleanup stopgap in tools/doit/maintenance.py and its\n  tests with the upstream #1342 fix\n- Replace the local coverage-needs assertion in tests/test_ci_workflow.py\n  with the upstream #1339 fix and remove the file from sync-exclude.toml\n- Add the ADR-9032 entries to mkdocs.yml and docs/TABLE_OF_CONTENTS.md\n- Record sync point c414996 in .config/pyproject_template/settings.toml\n\nAddresses #213\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sesdJ454hHey7HADWJ\n\n---------\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-11-30T18:09:10Z",
          "tree_id": "139f973991204e0e30184b2b272f59d31f10311b",
          "url": "https://github.com/endavis/opnsense-openapi/commit/b7c330081e02669b53ea2f62661748897ee45e4f"
        },
        "date": 1796062202011,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 631.6703597045914,
            "unit": "iter/sec",
            "range": "stddev: 0.0008873605204843156",
            "extra": "mean: 1.5831042008487821 msec\nrounds: 707"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1003.4638532152242,
            "unit": "iter/sec",
            "range": "stddev: 0.000046482899970909265",
            "extra": "mean: 996.5481036470566 usec\nrounds: 1042"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "236d05bdd8193477312bffe0b426521459f4868a",
          "message": "chore(deps): bump filelock to 4.3.3 (merges PR #221, addresses #220)\n\npip-audit flagged filelock 4.2.4 (transitive via pre-commit/virtualenv\nand pip-audit[filecache]/cachecontrol); fixed in 4.3.x. Lock-only change\nvia `uv lock --upgrade-package filelock`.\n\nAddresses #220\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sep1mFEi2dNZrx9a9t\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-07T17:44:57Z",
          "tree_id": "455822fa2e4349a481858abbdf4a7600616981fb",
          "url": "https://github.com/endavis/opnsense-openapi/commit/236d05bdd8193477312bffe0b426521459f4868a"
        },
        "date": 1796665673630,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 507.9367874359357,
            "unit": "iter/sec",
            "range": "stddev: 0.00006974604825218425",
            "extra": "mean: 1.968748916667365 msec\nrounds: 528"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 676.3852135037592,
            "unit": "iter/sec",
            "range": "stddev: 0.000032028343978390875",
            "extra": "mean: 1.4784474586898138 msec\nrounds: 702"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b2854258152de3bec82fc376ac1750672f16758b",
          "message": "chore: synchronize with pyproject-template cff4fcb (merges PR #224, addresses #222)\n\nSyncs the following template improvements:\n- endavis/pyproject-template#1372 (rename doit tasks to <target>_<action>, ADR-9033; no aliases)\n- endavis/pyproject-template#1374 (test that docs name only real doit tasks)\n- endavis/pyproject-template#1353 (weekly mutation run keeps one surviving-mutants issue)\n- endavis/pyproject-template#1371 (doit repo_actions_policy)\n- endavis/pyproject-template#1368 (document the Actions event policy for dependabot workflows)\n- endavis/pyproject-template#1364 (distinct dependabot catch-all group names)\n- endavis/pyproject-template#1360 (type-check shipped tests where tests/ is a package)\n- endavis/pyproject-template#1366 (minor/patch dev dependency bumps)\n- endavis/pyproject-template#1365 (setup-uv 10.4.0 -> 10.4.2)\n\nProject-specific:\n- Rename project task `generate` to `code_generate` to follow the naming rule.\n- Rename task references in CLAUDE.md and project docs.\n- Pin setup-uv 10.4.2 in generate-matrix.yml to match the other workflows.\n- dependabot-automerge.md policy JSON also allows schedule and\n  workflow_dispatch, matching this repo's dependabot-automerge.yml.\n\nBREAKING CHANGE: doit task names changed with no aliases (e.g. check ->\ncode_check, test -> code_test, issue -> issue_create, pr -> pr_create,\ngenerate -> code_generate). See ADR-9033 for the full table.\n\nAddresses #222\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sep1mFEi2dNZrx9a9t\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-07T20:01:53Z",
          "tree_id": "f7fd576206d0b3ff6d00793ddd907b51abdea9b7",
          "url": "https://github.com/endavis/opnsense-openapi/commit/b2854258152de3bec82fc376ac1750672f16758b"
        },
        "date": 1796673759783,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 529.3241227371332,
            "unit": "iter/sec",
            "range": "stddev: 0.0002613727601648201",
            "extra": "mean: 1.8892016385518262 msec\nrounds: 581"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1012.3697989305402,
            "unit": "iter/sec",
            "range": "stddev: 0.000026266339505662362",
            "extra": "mean: 987.7813433948667 usec\nrounds: 1060"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "d6efc464457b308a590817d9b402daecfcddb746",
          "message": "chore(deps): bump pip-licenses from 5.5.5 to 6.0.1 (merges PR #230)\n\nBumps [pip-licenses](https://github.com/raimon49/pip-licenses) from 5.5.5 to 6.0.1.\n- [Release notes](https://github.com/raimon49/pip-licenses/releases)\n- [Changelog](https://github.com/raimon49/pip-licenses/blob/master/CHANGELOG.md)\n- [Commits](https://github.com/raimon49/pip-licenses/compare/v-5.5.5...v-6.0.1)\n\n---\nupdated-dependencies:\n- dependency-name: pip-licenses\n  dependency-version: 6.0.1\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-12-14T12:55:36Z",
          "tree_id": "d704ad8caf95acb174bf120aafbde26a010913b2",
          "url": "https://github.com/endavis/opnsense-openapi/commit/d6efc464457b308a590817d9b402daecfcddb746"
        },
        "date": 1797252981471,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 854.4480564600519,
            "unit": "iter/sec",
            "range": "stddev: 0.00004113425286139097",
            "extra": "mean: 1.1703461578963203 msec\nrounds: 855"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1368.4359709208638,
            "unit": "iter/sec",
            "range": "stddev: 0.000018623683437988312",
            "extra": "mean: 730.761264136508 usec\nrounds: 1450"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "283ae295892662a9d3669f49a48ce4375e1b6469",
          "message": "chore: synchronize with pyproject-template a9a9373 (merges PR #232, addresses #231)\n\nSyncs the following template improvements:\n- endavis/pyproject-template#1388 (--print-template for doit issue_create and pr_create)\n- endavis/pyproject-template#1389 (create-issue skill)\n- endavis/pyproject-template#1390 (create-pr skill extracted from implement-issue)\n- endavis/pyproject-template#1392 (drop the raw gh issue example from CONTRIBUTING.md)\n- endavis/pyproject-template#1393 (isolate the click context per test in conftest)\n- endavis/pyproject-template#1394 (dangerous-command hook blocks name-based and broadcast kills)\n- endavis/pyproject-template#1395 (full-matrix label tests every version on every OS)\n- endavis/pyproject-template#1396 (doit task rename listed in consumer notes)\n- endavis/pyproject-template#1397 (doit naming extra-targets in pyproject.toml)\n- dev-dependency floor bumps (pyproject-fmt, types-pyyaml, mutmut, hypothesis,\n  pip-licenses, cyclonedx-bom)\n\nHand-merged: ci.yml (keeps the opnsense-source job), tests/conftest.py\n(keeps project fixtures), pyproject.toml, AGENTS.md, CONTRIBUTING.md,\ndocs/development/ci-cd-testing.md. Skipped per plan: .pre-commit-config.yaml,\ndependabot-automerge.md, README.template.md, bootstrap.py.\n\nSync point: cff4fcb -> a9a9373.\n\nAddresses #231\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T15:45:59Z",
          "tree_id": "d7e1dcfb4399fb58e4052e4ab39be8e6814ce73e",
          "url": "https://github.com/endavis/opnsense-openapi/commit/283ae295892662a9d3669f49a48ce4375e1b6469"
        },
        "date": 1797436004328,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 492.33524949370116,
            "unit": "iter/sec",
            "range": "stddev: 0.0016699670481686898",
            "extra": "mean: 2.031136306060478 msec\nrounds: 660"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1050.9573161234998,
            "unit": "iter/sec",
            "range": "stddev: 0.00004954241739771329",
            "extra": "mean: 951.5134293831666 usec\nrounds: 1232"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8a01749912d96349e7e61598644612f3c28dd92b",
          "message": "chore(test): kill behavioral surviving mutants from #226 (merges PR #236, addresses #233)\n\nAdds behavior tests for the 14 surviving mutants that #226's triage\nmarked as real gaps:\n\n- specs: numeric, not lexical, version ordering (24.1.10 beats 24.1.9)\n  in floor and highest modes\n- OPNsenseClient.get/post: positional path parameters reach the URL\n- FunctionProxy.asyncio/asyncio_detailed: the proxy's own client is passed\n- SourceDownloader.download: a partial cache is kept without force\n- APIWrapper: api_key or api_secret alone does not set basic auth\n- endpoints._is_param, ControllerParser._to_controller,\n  _auto_generate_client: flipped conditions\n\n`uv run mutmut run <the 14 names>` reports every one killed. No\nproduction code changes.\n\nAddresses #233\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T16:26:45Z",
          "tree_id": "1dd8063b1f812bbf3fc4500664762ddd0ee01b12",
          "url": "https://github.com/endavis/opnsense-openapi/commit/8a01749912d96349e7e61598644612f3c28dd92b"
        },
        "date": 1797438452156,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 506.5365428342581,
            "unit": "iter/sec",
            "range": "stddev: 0.00046972458448321604",
            "extra": "mean: 1.9741912289380592 msec\nrounds: 546"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 679.3428548705438,
            "unit": "iter/sec",
            "range": "stddev: 0.000031221976668756474",
            "extra": "mean: 1.4720107716310067 msec\nrounds: 705"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "7a1b16eeaa6fa63067718ddfbd91062396188dc5",
          "message": "chore: mark tmp/opnsense_source rebuildable for worktree removal (merges PR #238, addresses #237)\n\n`doit pr_merge` kept the #233 worktree because tmp/opnsense_source/,\nthe OPNsense source cache SourceDownloader writes during tests and\nmutmut runs, is not a built-in rebuildable name. Declare it in\n[tool.pyproject-template.worktree].rebuildable so the worktree is\nremoved after merge, and test that the project setting is read, that\nthe cache no longer counts as a leftover, and that tmp/agents/ notes\nstill do.\n\nAddresses #237\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T16:34:17Z",
          "tree_id": "c308edb824f2a015758efdb769f7f2649fc4546c",
          "url": "https://github.com/endavis/opnsense-openapi/commit/7a1b16eeaa6fa63067718ddfbd91062396188dc5"
        },
        "date": 1797438896376,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 526.8478287998507,
            "unit": "iter/sec",
            "range": "stddev: 0.004496999428807524",
            "extra": "mean: 1.8980812776204865 msec\nrounds: 706"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 991.9982456036654,
            "unit": "iter/sec",
            "range": "stddev: 0.00002680791194514363",
            "extra": "mean: 1.0080662989393345 msec\nrounds: 1037"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "b618bbca515400c07f61c0cf005551c5180ce14c",
          "message": "chore(test): add golden-file test for OpenApiGenerator output (merges PR #239, addresses #234)\n\nRuns OpenApiGenerator.generate() on inline controllers and fixture model\nXML that cover every response-pattern branch and keyword in\n_add_path_to_spec, every field-type path in _parse_model_nodes, the\nsearch schema, path-parameter expansion and additional-method\noperations, and compares the output with a committed expected.json,\nparsed and byte for byte.\n\nRegenerate with OPNSENSE_UPDATE_GOLDEN=1 (the test skips after\nrewriting); docs/development/heuristics.md describes the review step.\nThe test is added to mutmut's test selection.\n\n`uv run mutmut run \"opnsense_openapi.generator.openapi_generator*\"`\nleaves 43 surviving generator mutants, down from 596 in #226's run;\nthe remaining ones are equivalent or unreachable (listed in the PR).\n\nAddresses #234\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T16:51:46Z",
          "tree_id": "4d320486f3c3eb9929d16ecdca88a7d12d203997",
          "url": "https://github.com/endavis/opnsense-openapi/commit/b618bbca515400c07f61c0cf005551c5180ce14c"
        },
        "date": 1797439946941,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 319.5246576295484,
            "unit": "iter/sec",
            "range": "stddev: 0.011173536296719832",
            "extra": "mean: 3.1296489210525444 msec\nrounds: 760"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1208.3828433605654,
            "unit": "iter/sec",
            "range": "stddev: 0.00007132680637622958",
            "extra": "mean: 827.552298921223 usec\nrounds: 1298"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "aff0427fbbe1c63d6b8ec1006e26b2873255b94b",
          "message": "chore(test): kill surviving mutants in openapi.py and validator.py (merges PR #240, addresses #235)\n\nAdds behavior tests to tests/test_openapi.py and tests/test_validator.py\nfor the real gaps in #235's fresh survivor list. They pin\n_get_operation's error text (the first five paths and \"(N more)\"),\n_build_sample_from_schema and _describe_schema output,\nsuggest_parameters, call_endpoint's request, validate_body's error\nreporting and validate_endpoints' results.\n\n`uv run mutmut run \"opnsense_openapi.openapi.*\" \"opnsense_openapi.validator.*\"`\nleaves 33 survivors, down from 229; all are equivalent (listed in the\nPR). No production code changes.\n\nAddresses #235\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T17:18:42Z",
          "tree_id": "9ec399ed0074b95a63d5676770b0730c9d85082f",
          "url": "https://github.com/endavis/opnsense-openapi/commit/aff0427fbbe1c63d6b8ec1006e26b2873255b94b"
        },
        "date": 1797441583178,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 504.25622086374824,
            "unit": "iter/sec",
            "range": "stddev: 0.00023251654267510247",
            "extra": "mean: 1.9831188166346956 msec\nrounds: 529"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 675.9270091625705,
            "unit": "iter/sec",
            "range": "stddev: 0.00004173339237663244",
            "extra": "mean: 1.4794496838333697 msec\nrounds: 699"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "9e5daee2a8e3faa64386b8b25d25e57149519122",
          "message": "chore(test): kill surviving mutants in parser/controller_parser.py (merges PR #245, addresses #242)\n\nAdds behavior tests to tests/test_parser.py for the real gaps among\n#242's 84 survivors. They pin _guess_http_method's GET keywords (each\nof list, export, show, fetch, info, overview and status alone makes a\nGET endpoint), class-file parsing (namespace, use imports, extends),\ninheritance merging, method-body extraction and docblock descriptions.\nMost drive parse_controller_file and parse_directory with PHP fixtures.\n\n`uv run mutmut run \"opnsense_openapi.parser.controller_parser.*\"`\nleaves 27 survivors, down from 84; all are equivalent (listed in the\nPR). No production code changes.\n\nAddresses #242\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T17:38:01Z",
          "tree_id": "29e00899912847a5f46b749bacb561687607c1e4",
          "url": "https://github.com/endavis/opnsense-openapi/commit/9e5daee2a8e3faa64386b8b25d25e57149519122"
        },
        "date": 1797442725565,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 470.9249578051176,
            "unit": "iter/sec",
            "range": "stddev: 0.0013386464201626143",
            "extra": "mean: 2.1234805746138203 msec\nrounds: 583"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 997.4926257337316,
            "unit": "iter/sec",
            "range": "stddev: 0.00003833255508232288",
            "extra": "mean: 1.00251367699528 msec\nrounds: 1065"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "6f770648d08c9482d94d8e3cea6dfc31aa0bde44",
          "message": "chore(test): kill surviving mutants in client/base.py (merges PR #246, addresses #241)\n\nAdds behavior tests for the real gaps among #241's 125 survivors:\n\n- _auto_generate_client: the exact openapi-python-client command line,\n  the config file content (read during the mocked call), the temp-file\n  cleanup after success and failure, and the stderr rendering in the\n  failure message\n- OPNsenseClient: constructor defaults and httpx.Client arguments, auth\n  precedence, base-URL handling, detect_version's endpoint order and\n  error reporting, and get_endpoint_info's default method\n- strict mode: UnknownEndpointError details, version fallback, and the\n  allowed-methods and suggestions text\n\n`uv run mutmut run \"opnsense_openapi.client.base.*\"` leaves 27\nsurvivors, down from 125; all are equivalent (listed in the PR). No\nproduction code changes.\n\nAddresses #241\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T17:54:39Z",
          "tree_id": "044333e304829f8c862beba0708c1b0d9048be22",
          "url": "https://github.com/endavis/opnsense-openapi/commit/6f770648d08c9482d94d8e3cea6dfc31aa0bde44"
        },
        "date": 1797443720275,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 510.2524268632224,
            "unit": "iter/sec",
            "range": "stddev: 0.00010297745425747109",
            "extra": "mean: 1.9598142945590706 msec\nrounds: 533"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 682.2222441070758,
            "unit": "iter/sec",
            "range": "stddev: 0.00002725967479432453",
            "extra": "mean: 1.465797998581601 msec\nrounds: 705"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "0da764134ea3581a579a83f45e3e904ce57df3e7",
          "message": "chore(test): kill surviving mutants in downloader/source_downloader.py (merges PR #247, addresses #243)\n\nAdds behavior tests to tests/test_source_downloader.py for the real gaps\namong #243's 57 survivors: the exact `git ls-remote --tags <repo>`\ncommand and subprocess arguments with tag parsing, the exact\ninvalid-version error text, and clean_cache recreating a cache directory\nwhose parent was removed.\n\n`uv run mutmut run \"opnsense_openapi.downloader.source_downloader.*\"`\nleaves 34 survivors, down from 57; all are equivalent (listed in the\nPR). No production code changes.\n\nAddresses #243\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T18:09:54Z",
          "tree_id": "6a9d4ea59f42631014bab5bcb7bcb678419e5af8",
          "url": "https://github.com/endavis/opnsense-openapi/commit/0da764134ea3581a579a83f45e3e904ce57df3e7"
        },
        "date": 1797444640762,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 768.5107066350022,
            "unit": "iter/sec",
            "range": "stddev: 0.001282447207895125",
            "extra": "mean: 1.3012180459769986 msec\nrounds: 957"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1404.1970484568076,
            "unit": "iter/sec",
            "range": "stddev: 0.000030532206328162894",
            "extra": "mean: 712.1507633839465 usec\nrounds: 1513"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "d80c7c1522e7bdd0ab7167102ef2bcb8bc6891f1",
          "message": "chore(test): kill surviving mutants in endpoints.py, specs.py and logging.py (merges PR #248, addresses #244)\n\nAdds behavior tests for the real gaps among #244's 58 survivors:\n\n- endpoints: path normalization with several `#`/`?` and the bare /api\n  root, template specificity (more literal segments win; on a tie the\n  first in the spec wins), and diff/suggest/resolve helpers\n- specs: the \"No bundled spec found\" and \"Available versions\" error\n  text, newest_spec_version, _normalize_version suffix handling and\n  latest_spec_per_series\n- logging: StructuredFileFormatter writes extra_fields under \"extra\"\n\n`uv run mutmut run \"opnsense_openapi.endpoints.*\" \"opnsense_openapi.specs.*\" \"opnsense_openapi.logging.*\"`\nleaves 13 survivors, down from 58; all are equivalent (listed in the\nPR). No production code changes.\n\nAddresses #244\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T18:23:35Z",
          "tree_id": "0e0ae5728c3237287062da2459e96c4a1d9cdb12",
          "url": "https://github.com/endavis/opnsense-openapi/commit/d80c7c1522e7bdd0ab7167102ef2bcb8bc6891f1"
        },
        "date": 1797445469215,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 863.2219927144841,
            "unit": "iter/sec",
            "range": "stddev: 0.00002514521536439377",
            "extra": "mean: 1.1584505589986238 msec\nrounds: 839"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1387.4647117364232,
            "unit": "iter/sec",
            "range": "stddev: 0.000021463657383388208",
            "extra": "mean: 720.7390512645846 usec\nrounds: 1463"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "366a2d7c1f705e0a2ebc0b974c0c690c457ca7a6",
          "message": "chore: mark lines with only equivalent mutants with pragma: no mutate (merges PR #256, addresses #254)\n\nAdds `# pragma: no mutate` to the 14 source lines whose every mutant\nsurvives and is equivalent, each with an \"Equivalent mutant: <reason>\"\ncomment on the line above. A line qualifies only when no killed or\ntimed-out mutant touches it, so no test-covered mutation is disabled.\nLog lines are left for the do_not_mutate_patterns step.\n\nA full `uv run mutmut run` goes from 3480 killed / 177 survived /\n1 timeout to 3480 killed / 162 survived / 1 timeout. Comments only;\nno behavior change.\n\nAddresses #254\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T18:54:32Z",
          "tree_id": "ee54b97fdf9a7bc6137d5226bb6672b80cdb1c28",
          "url": "https://github.com/endavis/opnsense-openapi/commit/366a2d7c1f705e0a2ebc0b974c0c690c457ca7a6"
        },
        "date": 1797447324636,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 801.4973412657054,
            "unit": "iter/sec",
            "range": "stddev: 0.0000838253195735722",
            "extra": "mean: 1.247664775058173 msec\nrounds: 858"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1380.1299252806493,
            "unit": "iter/sec",
            "range": "stddev: 0.000018850841336789344",
            "extra": "mean: 724.5694638471447 usec\nrounds: 1466"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "1eae1b0000d30e337b63ea9ca3cbc05b3e1903ec",
          "message": "chore: synchronize with pyproject-template e543f1d (merges PR #258, addresses #257)\n\nSyncs the following template improvements:\n- endavis/pyproject-template#1399 (accept triaged equivalent mutants in the\n  weekly mutation tracking issue via .config/mutation-accepted.toml)\n- endavis/pyproject-template#1401 (downstream projects can add accepted\n  mutants without failing shipped tests)\n\nProject-specific:\n- ci-cd-testing.md merged by hand, keeping the opnsense-source job rows.\n\nAddresses #257\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T21:20:56Z",
          "tree_id": "32e1939753b2c00dc0b30ef0665cc7016e9cc84b",
          "url": "https://github.com/endavis/opnsense-openapi/commit/1eae1b0000d30e337b63ea9ca3cbc05b3e1903ec"
        },
        "date": 1797456101120,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 555.319322267565,
            "unit": "iter/sec",
            "range": "stddev: 0.0000442567089944926",
            "extra": "mean: 1.8007657214531032 msec\nrounds: 578"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 773.3254978526827,
            "unit": "iter/sec",
            "range": "stddev: 0.000045590953828113154",
            "extra": "mean: 1.2931165502453128 msec\nrounds: 816"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5362cb4c64b52f0a437a4996f0efae8130fdbdef",
          "message": "refactor: remove the no-op post_patterns block from _guess_http_method (merges PR #260, addresses #252)\n\nThe post_patterns branch and the fall-through both returned \"POST\", so no\ninput could tell them apart, and the parameters argument was never read.\nRemove both; the documented default (non-GET-like names are POST) is kept.\n\nAddresses #252\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T21:32:04Z",
          "tree_id": "b54adfe70c35a5426c50114f87d58f65855838a2",
          "url": "https://github.com/endavis/opnsense-openapi/commit/5362cb4c64b52f0a437a4996f0efae8130fdbdef"
        },
        "date": 1797456766507,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 638.271080628491,
            "unit": "iter/sec",
            "range": "stddev: 0.0004028817743150487",
            "extra": "mean: 1.5667324281954351 msec\nrounds: 759"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1186.935973518057,
            "unit": "iter/sec",
            "range": "stddev: 0.00005530233713661091",
            "extra": "mean: 842.5054276820155 usec\nrounds: 1286"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2da1d8b6ef47b3c2017916d66cf2e17855f39ae1",
          "message": "chore: accept the remaining equivalent mutants in .config/mutation-accepted.toml (merges PR #261, addresses #259)\n\nRecord all 144 survivors of a full mutmut run on 5362cb4 as accepted\nequivalent mutants (142 entries; identical diffs in one function share an\nentry). Each reason comes from the module's triage list in PRs #239, #240,\n#245-#248, so the weekly mutation report (#226) closes and reopens only for\na new, untriaged survivor.\n\nAddresses #259\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T21:52:02Z",
          "tree_id": "f9a10396ed3733112e8a747fa553d2756325eade",
          "url": "https://github.com/endavis/opnsense-openapi/commit/2da1d8b6ef47b3c2017916d66cf2e17855f39ae1"
        },
        "date": 1797457965288,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 894.4210804157536,
            "unit": "iter/sec",
            "range": "stddev: 0.0005514488083479669",
            "extra": "mean: 1.118041627032281 msec\nrounds: 984"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1471.9113433166763,
            "unit": "iter/sec",
            "range": "stddev: 0.000023867585872860873",
            "extra": "mean: 679.3887448048927 usec\nrounds: 1540"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3e1f171c9091ea50700b65aa4173fd5ad0448125",
          "message": "fix: treat an empty OpenAPI operation as present in _get_operation (merges PR #262, addresses #251)\n\n_get_operation compared the path item and the operation with {} to decide\nwhether they were missing, so a valid empty operation ({\"post\": {}}) raised\n\"Method 'POST' not found ... Available methods: POST\", and an empty path\nitem raised the path-not-found error for a path that exists. Test\nmembership instead; the error messages for a truly absent path or method\nare unchanged.\n\nAddresses #251\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T22:01:10Z",
          "tree_id": "c3decc8b3d86a405d0c5ccae4e80749fec1d03a1",
          "url": "https://github.com/endavis/opnsense-openapi/commit/3e1f171c9091ea50700b65aa4173fd5ad0448125"
        },
        "date": 1797458510138,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 518.7574085823445,
            "unit": "iter/sec",
            "range": "stddev: 0.00012629491771653083",
            "extra": "mean: 1.9276833129627793 msec\nrounds: 540"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 678.4133247814058,
            "unit": "iter/sec",
            "range": "stddev: 0.00012365299885466177",
            "extra": "mean: 1.4740276516859598 msec\nrounds: 712"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3b3bff70a508773cbf8ef069178041e58abe9602",
          "message": "fix: keep the request body on the extra POST of a GET-primary endpoint (merges PR #263, addresses #250)\n\n_add_path_to_spec cleared request_body whenever the primary method was GET,\nbefore the per-operation loop, so an extra POST on a GET-primary mutation\naction (set/add/update) was generated without a body. The loop already\ngives GET operations no body, so remove the early clear.\n\nThe golden file changes only in params/updateRead's post requestBody. The\ngenerated 26.7.7 spec is byte-identical before and after.\n\nAddresses #250\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T22:09:14Z",
          "tree_id": "fc86fabb769a82398ccd518353e42eaee37f41c1",
          "url": "https://github.com/endavis/opnsense-openapi/commit/3b3bff70a508773cbf8ef069178041e58abe9602"
        },
        "date": 1797459000833,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 555.7557084997386,
            "unit": "iter/sec",
            "range": "stddev: 0.00015523136713961467",
            "extra": "mean: 1.7993517380136281 msec\nrounds: 584"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 800.9479784527613,
            "unit": "iter/sec",
            "range": "stddev: 0.00003040069013730927",
            "extra": "mean: 1.2485205367916146 msec\nrounds: 829"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "c0bc41f98b3301e84dfc354c0c7e0ebc8d3c15dc",
          "message": "feat: add specs for OPNsense 26.7.8 through 26.7.11 (merges PR #264, addresses #249)\n\nGenerate the four newest stable OPNsense releases with the current\ngenerator (`doit code_generate -v <version>`), so these versions resolve to\ntheir own spec instead of falling back to 26.7.7. Add a test that 26.7.11\nresolves exactly.\n\nAddresses #249\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1scZ3Ysa2Njj2SWPke7\n\nCo-authored-by: Claude Opus 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-16T22:16:34Z",
          "tree_id": "671a554251ffc32c121ac6aa6c144b3a6d933cf9",
          "url": "https://github.com/endavis/opnsense-openapi/commit/c0bc41f98b3301e84dfc354c0c7e0ebc8d3c15dc"
        },
        "date": 1797459454559,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 611.7437508427181,
            "unit": "iter/sec",
            "range": "stddev: 0.0013377387555769838",
            "extra": "mean: 1.6346713777172759 msec\nrounds: 736"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1214.7956061958107,
            "unit": "iter/sec",
            "range": "stddev: 0.00003243386990508546",
            "extra": "mean: 823.18374786648 usec\nrounds: 1289"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "c53b49975ecd61f866c3cd25c808e661fda10f75",
          "message": "release: v0.9.0 (merges PR #265)\n\nchore: update changelog for v0.9.0",
          "timestamp": "2026-12-16T22:24:26Z",
          "tree_id": "2bc699081d534a1bdde823dfc4b2785ce59c1e3d",
          "url": "https://github.com/endavis/opnsense-openapi/commit/c53b49975ecd61f866c3cd25c808e661fda10f75"
        },
        "date": 1797459907455,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 444.3791256855375,
            "unit": "iter/sec",
            "range": "stddev: 0.009316371844562226",
            "extra": "mean: 2.2503307248226703 msec\nrounds: 705"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1024.291517812559,
            "unit": "iter/sec",
            "range": "stddev: 0.000029509090396799497",
            "extra": "mean: 976.2845660731085 usec\nrounds: 1067"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "c93597405fc33efb70dd7156f9cd348c9c6f1da0",
          "message": "chore: upgrade docutils to 0.23.2 (merges PR #281, addresses #279)\n\npip-audit reports CVE-2026-144963 and CVE-2026-144966 against docutils\n0.22.4, both fixed in 0.23.1. docutils is a transitive, development-only\ndependency (twine -> readme-renderer -> docutils), so only uv.lock changes.\n\nAddresses #279\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1seC9FAaF8YrXrcsB25\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T14:33:52Z",
          "tree_id": "a12ab79389077686bda8a2ca4bbc7c7d5c3cffab",
          "url": "https://github.com/endavis/opnsense-openapi/commit/c93597405fc33efb70dd7156f9cd348c9c6f1da0"
        },
        "date": 1798122897716,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 828.7673383220949,
            "unit": "iter/sec",
            "range": "stddev: 0.00006962284396303301",
            "extra": "mean: 1.2066112571769287 msec\nrounds: 836"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1390.2956154621477,
            "unit": "iter/sec",
            "range": "stddev: 0.00002903995128760406",
            "extra": "mean: 719.271490809953 usec\nrounds: 1469"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a137396777b4dceac85897cd71072a38b1e92e15",
          "message": "chore: synchronize with pyproject-template 30fef38 (merges PR #282, addresses #280)\n\n* chore: synchronize with pyproject-template 30fef38\n\nMoves the template sync point from e543f1d to 30fef38 (60 commits).\n\nSyncs the following template improvements:\n- Command hook split into an entry file and command_hook/ parts, started\n  through its launcher on every host, with wider coverage of destructive,\n  release and credential-reading commands\n  (endavis/pyproject-template#1434 to #1440, #1496, #1499, #1500, #1504)\n- Versioned repository settings with repo_settings_check and\n  repo_settings_sync (endavis/pyproject-template#1493, #1495, #1497, #1507)\n- Three-way drift check (endavis/pyproject-template#1494, #1498, #1501)\n- Release workflow limited to vX.Y.Z tags, and checked inputs for the\n  release tasks (endavis/pyproject-template#1444, #1445, #1478, #1479)\n- Stricter Dependabot auto-merge, issue-link and breaking-change checks\n  (endavis/pyproject-template#1410, #1456, #1480)\n- Skill tests that check commands and structure, not wording\n  (endavis/pyproject-template#1490, #1491, #1492)\n\nProject changes:\n- Remove the request-rebase job from dependabot-automerge.yml. Dependabot\n  refuses its comments because they come from github-actions[bot]. The\n  workflow and its test now match the template and leave sync-exclude.toml.\n- Tolerate a skipped opnsense-source job in tests/test_workflow_gates.py.\n- Raise development dependency minimums. pymdown-extensions 14 is left to\n  Dependabot.\n\nAddresses #280\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1seC9FAaF8YrXrcsB25\n\n* chore: add griffe to the dev extra for the breaking-change workflow\n\nThe synced workflow runs the griffe command from uv.lock. The locked\nmkdocstrings-python 2.0.3 depends on griffelib, which has no command, so\nthe job could not start griffe (endavis/pyproject-template#1513).\n\nAddresses #280\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1seC9FAaF8YrXrcsB25\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T14:43:23Z",
          "tree_id": "955edc942c561aba2a5cb601c8cba001d3fe143c",
          "url": "https://github.com/endavis/opnsense-openapi/commit/a137396777b4dceac85897cd71072a38b1e92e15"
        },
        "date": 1798123453083,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 681.9467321315838,
            "unit": "iter/sec",
            "range": "stddev: 0.00005591331006372441",
            "extra": "mean: 1.4663901927856835 msec\nrounds: 721"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1017.699082381486,
            "unit": "iter/sec",
            "range": "stddev: 0.000038951295105444835",
            "extra": "mean: 982.6087271887196 usec\nrounds: 1074"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "409f6b54f6a94acafb2164e724542c9c845a386b",
          "message": "fix: replace regenerate_all_specs.sh with a tested doit task (merges PR #305, addresses #267)\n\nAdd `doit code_specs_regenerate`, which regenerates every bundled spec (or the\nversions given with -v) and replaces tools/regenerate_all_specs.sh.\n\n- Each version is generated into a scratch directory and moved over its\n  committed spec only on success, so a failed version keeps its spec.\n- Other versions still run after a failure; a summary lists the failures and\n  the task exits non-zero if any failed.\n- `--jobs` (default 3) bounds how many versions run in parallel.\n- A source clone the task created is removed after use; source already in the\n  cache is never deleted.\n\nAddresses #267\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:02:46Z",
          "tree_id": "1334ce6804be1e92e780f7baa6eda5964f2457b9",
          "url": "https://github.com/endavis/opnsense-openapi/commit/409f6b54f6a94acafb2164e724542c9c845a386b"
        },
        "date": 1798124622049,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 860.1098974099067,
            "unit": "iter/sec",
            "range": "stddev: 0.00001905820024612228",
            "extra": "mean: 1.162642126327521 msec\nrounds: 847"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1408.1376439884275,
            "unit": "iter/sec",
            "range": "stddev: 0.000023161213091721335",
            "extra": "mean: 710.1578487509125 usec\nrounds: 1481"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2c6a6c9c6389da334f8b3d5b4187b584193c0f40",
          "message": "fix: generate valid OpenAPI specs and declare the /api prefix once (merges PR #306, addresses #268)\n\nfix: generate valid OpenAPI 3.0 specs with a single /api prefix\n\n- Server URL is now https://{host}; paths keep their /api/ prefix, so server URL plus\n  path is the real endpoint URL.\n- Omit requestBody when an operation has none instead of writing null.\n- Put every response $ref under the media type's schema.\n- Give addItem, setItem, delItem and toggleItem the status response instead of the\n  paginated search response.\n- Omit an empty required list from the status response schema.\n- APIWrapper tolerates a null requestBody, no longer warns about an empty base path, and\n  requests /api once for specs that still declare it in the server URL.\n- The generated client's base URL no longer gets an /api suffix.\n- Tests validate generated output against the OpenAPI 3.0 JSON Schema (fixture with\n  source and licence recorded next to it) using jsonschema.\n\nThe servers value changes for anyone reading the generated JSON directly. Bundled specs\nare regenerated separately.\n\nAddresses #268\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:06:49Z",
          "tree_id": "5c960bf6d3a643453f3c713e8ecf00ed43654327",
          "url": "https://github.com/endavis/opnsense-openapi/commit/2c6a6c9c6389da334f8b3d5b4187b584193c0f40"
        },
        "date": 1798124857361,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 768.2435073119192,
            "unit": "iter/sec",
            "range": "stddev: 0.0008968717178656309",
            "extra": "mean: 1.3016706167800827 msec\nrounds: 882"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1365.8528036614632,
            "unit": "iter/sec",
            "range": "stddev: 0.000018541462285703574",
            "extra": "mean: 732.14331538456 usec\nrounds: 1430"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "19841a055be852693144ea6f6386bb4038f0c321",
          "message": "fix: resolve every OPNsense version string with one rule (merges PR #307, addresses #283, #278)\n\nfix: resolve pre-release, hotfix and unbundled-series versions with one rule\n\nfind_best_matching_spec now parses pre-release tags (27.1.a, 27.1.b,\n26.7.r2) and pN hotfix suffixes (26.7.11p3, 26.7.11p3_1), ordering a\npre-release before its release. A string that is not a version raises\nInvalidVersionError, a FileNotFoundError subclass, which the CLI reports\nwithout a traceback.\n\nA series with no spec to pick falls back to the newest older spec of any\nseries with a warning, on every surface; resolve_validation_spec now uses\nthe same function. A version older than every bundled spec still raises\nFileNotFoundError. is_version_covered stays False for versions that only\nresolve through floor or fallback.\n\ndownload, generate and setup validate the whole version string and drop a\nleading \"v\" before naming files.\n\nADR-0001 and the spec-version-resolution page record the cross-series\nrule and the suffix handling, and no longer claim that floor matching\nguarantees an endpoint exists on the box.\n\nBREAKING CHANGE: find_best_matching_spec, endpoint_exists and the client\nno longer raise for a version in a series with no bundled spec; they use\nthe newest older spec and log a warning.\n\nAddresses #283, #278\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:11:10Z",
          "tree_id": "e384f768d6fe3cf10eeb60f225154ea8f92d3241",
          "url": "https://github.com/endavis/opnsense-openapi/commit/19841a055be852693144ea6f6386bb4038f0c321"
        },
        "date": 1798125118401,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 660.8306844349675,
            "unit": "iter/sec",
            "range": "stddev: 0.0035499913641116898",
            "extra": "mean: 1.513246923234253 msec\nrounds: 977"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 1443.0206791827268,
            "unit": "iter/sec",
            "range": "stddev: 0.00011483090061543066",
            "extra": "mean: 692.9907619663239 usec\nrounds: 1546"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "d300492584e0cd6c6ecc3427d70a9a9df619cfa3",
          "message": "fix: take HTTP methods and descriptions from the PHP action itself (merges PR #308, addresses #269, #293)\n\n* fix: take the HTTP method from the PHP body instead of name substrings (#269)\n\nThe parser guessed GET or POST from substrings anywhere in the action name, so\nsaveWidgets (contains \"get\") and updateBlocklist (contains \"list\") were published as\nGET although their bodies act only on POST, and 17 download and statistics actions were\npublished as POST although their bodies act only on GET.\n\nThe method now comes from the request-method checks in the PHP body:\n- a check that wraps the work restricts the action to that method;\n- an early `if (!isPost()) { return ...; }` restricts what follows it;\n- work outside any check, or `isGet() || isPost()`, lists both methods;\n- a call to a gated helper or parent action (`downloadRulesBase`, `delBase`,\n  `parent::setAction()`) is gated the same way, also when it lives in a parent class.\nOnly when the body checks neither method does the name decide, and keywords now match\nat the start of the name or as a whole word, not anywhere inside it.\n\nApiEndpoint gains `method_from_php` (default False) so a later change can mark the\nname-derived methods as inferred. The rule is recorded in ADR-0002.\n\nPublished methods change for strict-mode callers. In 26.7.11 these paths change:\nPOST only: core/dashboard/saveWidgets, core/system/dismissStatus,\nunbound/settings/updateBlocklist, unbound/diagnostics/testBlocklist,\ndiagnostics/interface/carpStatus. GET and POST: core/firmware/status,\ncaptiveportal/access/status, firewall/alias/export. GET only: the 17 download and\nstatistics actions of the issue, plus firewall/{filter,d_nat,npt,one_to_one,source_nat}\ndownloadRules, which delegate to a GET-only helper.\n\nThe bundled specs are not regenerated here.\n\nAddresses #269\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\n* fix: describe an action only by the docblock directly above it (#293)\n\n`_extract_description` took the last docblock anywhere before the method, so an action\nwith no docblock of its own was described by the previous method's, or by the class's\n(\"Class GroupController\"). Only a docblock separated from the method by whitespace,\nattributes or the abstract/final/static modifiers now counts; otherwise the description\nis empty and the generator falls back to the action name.\n\nAddresses #293\nShares the branch of #269, which changes the same parser.\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:15:36Z",
          "tree_id": "1df3c0054f0e6bd987cab04ce7ee151db777f910",
          "url": "https://github.com/endavis/opnsense-openapi/commit/d300492584e0cd6c6ecc3427d70a9a9df619cfa3"
        },
        "date": 1798125382699,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 482.78573884659136,
            "unit": "iter/sec",
            "range": "stddev: 0.00035109204458820623",
            "extra": "mean: 2.0713122189339503 msec\nrounds: 507"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 338.877165272028,
            "unit": "iter/sec",
            "range": "stddev: 0.00005717088327801993",
            "extra": "mean: 2.9509217571424937 msec\nrounds: 350"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "764752f8385cdad46cb76c28f0c88d18190c3a6d",
          "message": "fix: read the value of DEBUG and keep the host's log handlers (merges PR #309, addresses #300)\n\nfix: honour false DEBUG values and keep the host's logging handlers\n\nsetup_logging now enables debug output only when DEBUG holds a true value\n(1, true, yes or on), so DEBUG=0 leaves it off. It removes only the handlers\nit added earlier, so calling it again does not duplicate output and handlers\nthat belong to the host application stay in place. The console handler\nresolves sys.stdout when it emits, so it never stays bound to a closed stream.\n\nAddresses #300\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:20:19Z",
          "tree_id": "d85906e89f9334d9a5ed9f8755d00ce4f5663efb",
          "url": "https://github.com/endavis/opnsense-openapi/commit/764752f8385cdad46cb76c28f0c88d18190c3a6d"
        },
        "date": 1798125667473,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 492.88059166900234,
            "unit": "iter/sec",
            "range": "stddev: 0.0010333487059445328",
            "extra": "mean: 2.0288889781879615 msec\nrounds: 596"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 455.58976448883544,
            "unit": "iter/sec",
            "range": "stddev: 0.0001364402829983203",
            "extra": "mean: 2.194957125786143 msec\nrounds: 477"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "457523dc961a9aad40075d4094ba8ee2ca7a3359",
          "message": "fix: match and compare endpoints the way the OPNsense router does (merges PR #310, addresses #284)\n\nEndpoint lookup now resolves the module, controller and action segments\nas the router does: the module ignores underscores and case, the\ncontroller drops underscores and capitalises each word but stays\ncase-sensitive, and the action ignores underscores and case. Parameter\nvalues keep their case and underscores. endpoint_exists and strict mode\ntherefore accept firewall/alias/search_item for searchItem. The previous\nliteral comparison remains as a fallback, so nothing that matched before\nstops matching.\n\ndiff_specs pairs a removed and an added endpoint that share a method and\na router key into a new SpecDiff.renamed field, so a renamed path\nparameter is no longer one removal plus one addition. added and removed\nkeep their types and now list only endpoints with no counterpart. The\ndiff command prints renames with a \"~\" marker and adds a \"renamed\" list\nto its JSON output.\n\nAddresses #284\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:24:38Z",
          "tree_id": "0ae24863b1e0255bf64088bf0e5ad5ac81dc6d39",
          "url": "https://github.com/endavis/opnsense-openapi/commit/457523dc961a9aad40075d4094ba8ee2ca7a3359"
        },
        "date": 1798125932831,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 493.2831131204108,
            "unit": "iter/sec",
            "range": "stddev: 0.0014001789672404385",
            "extra": "mean: 2.0272333947825603 msec\nrounds: 575"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 460.5160730210832,
            "unit": "iter/sec",
            "range": "stddev: 0.00007396458839103878",
            "extra": "mean: 2.171476868200903 msec\nrounds: 478"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2c05bdeb8ea69251bf5aa5215908a7058ab7f2dd",
          "message": "chore: replace the deprecated jsonschema RefResolver in the spec validator (merges PR #311, addresses #301)\n\n* chore: replace the deprecated jsonschema RefResolver in the spec validator\n\nSpecValidator no longer builds a RefResolver. It attaches the spec's\ncomponents to each response schema it validates, so jsonschema resolves\n#/components/... references itself and no new dependency is needed. It also\nsends requests through a new public OPNsenseClient.get_raw method, which\nreturns the response without checking the endpoint, raising on status or\nparsing the body, instead of reaching into the client's private httpx client.\n\nAddresses #301\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\n* fix: accept only API paths in OPNsenseClient.get_raw\n\nBREAKING CHANGE: SpecValidator no longer has a resolver attribute. The validator resolves references itself, so there is nothing to replace it with.\n\nAddresses #301\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:32:48Z",
          "tree_id": "d316d2a7cda44666796f251b15cbc35b673eadbe",
          "url": "https://github.com/endavis/opnsense-openapi/commit/2c05bdeb8ea69251bf5aa5215908a7058ab7f2dd"
        },
        "date": 1798126419384,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 498.97087344580956,
            "unit": "iter/sec",
            "range": "stddev: 0.0015868061848041814",
            "extra": "mean: 2.0041249965036374 msec\nrounds: 572"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 451.97187650955885,
            "unit": "iter/sec",
            "range": "stddev: 0.00008166730635449013",
            "extra": "mean: 2.212527044210572 msec\nrounds: 475"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2d738735465972e60801ba1f9e888f4d735fb273",
          "message": "fix: percent-encode path parameters when building request URLs (merges PR #312, addresses #287)\n\nEach path parameter is now sent as exactly one percent-encoded path\nsegment, in OPNsenseClient.get/post and in APIWrapper.call_endpoint.\n\n- Values are encoded with quote(value, safe=\"\") and the URL is built by\n  concatenation instead of urljoin.\n- An empty value, \".\" or \"..\" raises ValueError before any request.\n  module, controller and command must also be single segments (no \"/\").\n- Strict mode checks the same encoded segments that are sent.\n- APIWrapper._format_path drops the double-brace replacement, which the\n  single-brace replacement above it made unreachable.\n\nBREAKING CHANGE: a path parameter containing \"/\" is encoded as \"%2F\"\ninstead of being split into several segments, and a value that is\nalready percent-encoded is encoded again (\"%\" becomes \"%25\"). Pass plain\nvalues, and pass several values for several segments. Empty values were\npreviously dropped silently and now raise ValueError.\n\nAddresses #287\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:36:20Z",
          "tree_id": "5f9cc9aac5f78882583a7c4eec89bf0d4636a8da",
          "url": "https://github.com/endavis/opnsense-openapi/commit/2d738735465972e60801ba1f9e888f4d735fb273"
        },
        "date": 1798126640352,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 821.9423515162515,
            "unit": "iter/sec",
            "range": "stddev: 0.000020858763156488825",
            "extra": "mean: 1.2166303368542604 msec\nrounds: 852"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 613.8751378046023,
            "unit": "iter/sec",
            "range": "stddev: 0.000033153407069206704",
            "extra": "mean: 1.6289957654520648 msec\nrounds: 631"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "e524162333210b81ffffdd2e680abc37354e7808",
          "message": "docs: record the Typer CLI, regex parsing and bundled-spec decisions in ADRs (merges PR #313, addresses #304)\n\nAdd three project ADRs and link each from the page that describes it.\n\n- ADR-0003: the CLI uses Typer; it takes precedence over template\n  ADR-9014 (click) for this project. ADR-9014 itself is unchanged.\n- ADR-0004: PHP is read with regular expressions and brace matching,\n  not a PHP parser.\n- ADR-0005: every generated spec is committed and shipped, and every\n  generator or parser change is followed by a full regeneration with\n  `doit code_specs_regenerate`.\n\nAddresses #304\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:40:09Z",
          "tree_id": "a39ac79b0a9e5fde111fddfca23a0d40451032df",
          "url": "https://github.com/endavis/opnsense-openapi/commit/e524162333210b81ffffdd2e680abc37354e7808"
        },
        "date": 1798126860666,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 583.0762853380563,
            "unit": "iter/sec",
            "range": "stddev: 0.0016338023543769364",
            "extra": "mean: 1.715041453658537 msec\nrounds: 820"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 624.6973800744557,
            "unit": "iter/sec",
            "range": "stddev: 0.00004174335829749674",
            "extra": "mean: 1.6007750822979492 msec\nrounds: 644"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "ac82cabb698c620cc8196cdda546218e3008042e",
          "message": "fix: take request-body keys, models and item schemas from the PHP (merges PR #314, addresses #270, #291)\n\n* fix: take the request-body key and model file from the PHP declarations (#270)\n\nThe generator wrapped every request body in the lower-case controller name and looked\nfor the model file under the controller's name, then the module's. The PHP states both.\n\nBody key. The parser now reads, per action, the first string-literal argument of\n`addBase`/`setBase` in the action body, in the helpers it calls and in the parent\nactions it delegates to (`$this->helper()` resolves from the concrete class,\n`parent::name()` above the calling class, a call cycle ends). An action that reads\n`getPost(static::$internalModelName)`, such as the inherited `set`, uses the controller's\n`$internalModelName`. Other `getPost(\"field\")` reads are flat form fields and state\nnothing. ApiEndpoint gains `body_key` and `body_key_from_php` (default None and False):\nfalse means the generator used the controller name, so a later change can publish the\ndistinction. Calls inside comments and string literals are ignored.\n\nModel file. `$internalModelClass` names the file (`OPNsense\\IPsec\\Swanctl` is\nmodels/OPNsense/IPsec/Swanctl.xml); the parser now normalises `\\\\` and a leading `\\`.\nA controller that declares a class gets that model, or none when the file does not\nexist; only a controller that declares none uses `<Controller>.xml`, and the module's\n`<Module>.xml` only when it extends a model base class. Controllers that declare the same\nclass share one schema, named after the class, which also removes the per-controller\ncopies.\n\nMeasured on the whole 26.7.11 source (26.7.7 in brackets), operations whose body refers to\na model, before -> after:\n- body key right / differs / undetermined: 43 / 108 / 22 -> 232 / 0 / 18\n  (43 / 108 / 21 -> 227 / 0 / 17). The remaining ones read no model key: they act on\n  other arguments (addApiKey, firmware update, tunables reset, alias update), read flat\n  fields or `$_POST` (IDS setRule, setRuleset), or read a key other than their model's\n  (IDS setRulesetproperties, openvpn export validatePresets, netflow setconfig).\n- controllers that declare a model class: right / missing / wrong 40 / 26 / 4 -> 70 / 0 / 0\n  (40 / 24 / 4 -> 68 / 0 / 0).\n- the generated 26.7.11 spec file goes from 1979304 to 1528922 bytes.\n\nPublished body keys change for most modelled add/set actions (for example\ncron/settings/addJob: `settings` -> `job`; core/tunables/setItem: `tunables` -> `sysctl`;\ncore/initial_setup/set: `initialsetup` -> `wizard`), and model schemas are renamed after\nthe model class. Callers that built a body under the old key must use the new one.\n\nADR-0002 and docs/development/heuristics.md describe the rule. The bundled specs are\nnot regenerated here. Existing tests changed: tests/test_openapi_generator_golden.py and\nits expected.json gain controllers for the new cases, and the Fallback/Settings\ncontroller now extends a model base class, because the module-file fallback is kept only\nfor those.\n\nAddresses #270\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\n* feat: describe item bodies with the item's own schema (#291)\n\n`addJob` and similar actions work on one item inside a model, but the spec gave them the\nschema of the whole model; `getItem`-style actions were described with the paginated\nsearch response.\n\nThe parser now records, per action, the kind of base call it delegates to\n(`base_call`: add, set, get or search), the dotted item path from its literal arguments\n(the second argument of `addBase`/`setBase`/`getBase`, the first of `searchBase`) as\n`item_path`, and the key `getBase` returns the item under as `response_key`. When an\naction calls a read before its mutation (`getBase` then `setBase`) the mutation decides.\nAll fields default to None.\n\nThe generator moves the node at the path (the `items` of an ArrayField, or a container)\nout of the model schema into a component named after the model and the path, for example\n`OPNsenseCronCronJobsJob`, and leaves a `$ref` in the model, so nothing is duplicated.\nTwo paths that spell one name get `_2`, `_3` in generation order. Then:\n- add/set request bodies carry the item under the key the PHP reads;\n- get responses are `{<getBase key>: item}`;\n- search responses are `<Item>Search` whose rows are items;\n- a path that does not resolve falls back to the whole model.\nSearch schemas are created only when referenced. A `get*Item` action with no PHP fact is\nno longer taken for a search by its name.\n\nMeasured on the whole 26.7.11 source (26.7.7 in brackets), generated spec file:\n1979304 bytes before #270, 1528922 after #270, 1506436 after this change\n(1943397 / 1501305 / 1479543). Body keys and model files are unchanged from #270.\nEvery `$ref` resolves and the output validates against the OpenAPI 3.0 schema.\n\nPublished schemas change: item bodies and responses now refer to item schemas, and\n`getItem` responses are single objects. ADR-0002 and docs/development/heuristics.md are\nupdated. The bundled specs are not regenerated here. Existing test changed: the golden\ntest and its expected.json gain item cases and the changed `getItem` response.\n\nAddresses #291. Follows #270 (same branch).\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:44:24Z",
          "tree_id": "03678d34c34354c8257d848c0085304c02e28f86",
          "url": "https://github.com/endavis/opnsense-openapi/commit/ac82cabb698c620cc8196cdda546218e3008042e"
        },
        "date": 1798127128733,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 798.344174449843,
            "unit": "iter/sec",
            "range": "stddev: 0.00007765496226900726",
            "extra": "mean: 1.252592593525371 msec\nrounds: 834"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 430.0913373155694,
            "unit": "iter/sec",
            "range": "stddev: 0.00003665557252966658",
            "extra": "mean: 2.3250875180177686 msec\nrounds: 444"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "9dc6ecfafae1e09c43ef4d0c1bf0aff36005ddcd",
          "message": "refactor: make OPNsenseClient the only client and stop generating code at runtime (merges PR #315, addresses #285)\n\nOPNsenseClient is the only object that sends requests. New methods work on its\nown session and on the spec resolved for the configured or detected version:\n\n- list_endpoints(): (path, METHOD, summary) for every operation\n- describe_endpoint(path, method): a frozen EndpointDescription with the path\n  and query parameters and the request and response schemas, $refs resolved\n  without following recursive, external or dangling references\n- call_endpoint(path, method, path_params=, params=, body=, validate_body=False):\n  encodes each path parameter as one segment, sends a JSON content type only\n  with a body, and raises UnknownEndpointError, ValueError, APIResponseError or\n  httpx errors\n\nThey accept the bundled specs as they are (server URL ending in /api, null\nrequestBody, $ref directly under the media type) and newly generated ones.\nget_raw refuses paths with \".\" or \"..\" segments, also when percent-encoded.\n\nbuild-client and setup use one helper, opnsense_openapi.client_builder, that\nbuilds the openapi-python-client command with a valid --meta (default none),\nthe fixed package name opnsense_openapi_client and the resolved spec version,\nchecks the generator version against the tested range (>=0.28,<0.31), runs it\nwith captured output and a timeout and reports its error output on failure.\nThe output directory is chosen by the user and never inside the package;\nsetup writes its spec there too.\n\nADR-0006 records the decision and amends ADR-0001, whose module-path half no\nlonger applies.\n\nBREAKING CHANGE: client.api, client.openapi, client.get_endpoint_info,\nAPIWrapper (opnsense_openapi.openapi), GeneratedAPI (opnsense_openapi.client),\nthe runtime code generation and the generated/ directory in the package are\nremoved, with no deprecation period. Use client.list_endpoints(),\nclient.describe_endpoint() and client.call_endpoint(); a migration table is in\ndocs/usage/generated-client.md. The build-client command now requires --output,\ndefaults to --meta none (the old default hatch was not a value the generator\naccepts) and its positional parameters changed; setup defaults --meta to none\nand --output to ./opnsense-client instead of writing into the package, and\nboth refuse an untested openapi-python-client version unless\n--allow-untested-generator is given.\n\nAddresses #285\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:48:21Z",
          "tree_id": "f250e7f2e3dcac1431a70b9b9bab4e15522b9d56",
          "url": "https://github.com/endavis/opnsense-openapi/commit/9dc6ecfafae1e09c43ef4d0c1bf0aff36005ddcd"
        },
        "date": 1798127348744,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 475.2758686853071,
            "unit": "iter/sec",
            "range": "stddev: 0.00023455069746338174",
            "extra": "mean: 2.104041180895988 msec\nrounds: 492"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 244.14505545298815,
            "unit": "iter/sec",
            "range": "stddev: 0.00009753120031657184",
            "extra": "mean: 4.095925670682104 msec\nrounds: 249"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "d68c4234ace7f77f6a7dd47d97dcece63f323938",
          "message": "fix: make the source downloader recover from failed downloads (merges PR #316, addresses #299)\n\nClone into a temporary directory inside the cache and rename it into place\nonce whole, with a completion marker, so an interrupted download leaves\nnothing behind and two processes fetching one version do not disturb each\nother. A cache directory made by an earlier version, with no marker, is\nreused when it has PHP controllers and git reports no missing tracked file.\n\nFailures now say what happened: a missing tag, a git error such as a network\nfailure, a missing git executable and a timeout are separate DownloadError\nsubclasses (still RuntimeError). Only a missing tag falls back to the\nv-prefixed name. Clone and tag listing have time limits.\n\nget_available_versions lists release tags only and sorts them with the\nversion ordering in specs.py. clean_cache validates its argument as a version.\n\nAddresses #299\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:51:56Z",
          "tree_id": "1b83590dcc3030d5f168e4008b9d35fa43f14f4e",
          "url": "https://github.com/endavis/opnsense-openapi/commit/d68c4234ace7f77f6a7dd47d97dcece63f323938"
        },
        "date": 1798127560777,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 587.207822867398,
            "unit": "iter/sec",
            "range": "stddev: 0.0013524613060303932",
            "extra": "mean: 1.7029745876287787 msec\nrounds: 679"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 354.31727102848924,
            "unit": "iter/sec",
            "range": "stddev: 0.00003420404453201856",
            "extra": "mean: 2.8223292561981657 msec\nrounds: 363"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "7688b5cc381748627281f676e4e4adc0230d082f",
          "message": "chore: tidy project tooling, packaging and the generate task (merges PR #317, addresses #303)\n\n- code_generate: describe what it does (generates a spec), take the version\n  as a required option instead of a default, and write to tmp/generated\n  unless -o is given. --bundled writes into the bundled specs directory and\n  replaces that version's committed spec; it cannot be combined with -o.\n- generate-matrix.yml: set up Python with the repository's Python versions\n  action, point uv at it and check the version uv runs, as the other\n  workflows do; the final check runs through uv.\n- .envrc.local.example: describe the shared uv cache default and how to move\n  it, instead of a per-checkout cache setting.\n- pyproject.toml: drop the wheel include that repeats the package directory;\n  the source distribution holds the package, its tests and the project\n  metadata.\n- package_sdist_check: builds the source distribution and the wheel from it,\n  checks both contents, that every bundled spec is in the wheel, and that the\n  installed wheel loads all specs. Fast tests cover the checks and the\n  packaging configuration.\n\nAddresses #303\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T15:56:11Z",
          "tree_id": "63ecab25cbe6cf7b2c7faa4f841124f4fdf9b89e",
          "url": "https://github.com/endavis/opnsense-openapi/commit/7688b5cc381748627281f676e4e4adc0230d082f"
        },
        "date": 1798127833893,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 780.7945554120528,
            "unit": "iter/sec",
            "range": "stddev: 0.000060572821147324394",
            "extra": "mean: 1.2807466356784019 msec\nrounds: 796"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 433.6261760614398,
            "unit": "iter/sec",
            "range": "stddev: 0.00004954480496292593",
            "extra": "mean: 2.306133843401353 msec\nrounds: 447"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "45ceb4e5ddbcf26fefbea8698456bda2660bd774",
          "message": "fix(test): run the live firewall test only when it is asked for (merges PR #318, addresses #295)\n\nfix: make the live firewall test opt-in\n\nA conftest hook now deselects tests marked live_opnsense unless the -m\nexpression names that marker, so a default run, or a run with any other\n-m expression, never sends requests even when the OPNSENSE_* variables are\nexported. The hook is used instead of an addopts entry because a -m given on\nthe command line replaces the one in addopts. The live test also fails when\nit made no request, and its docstring and the spec path routing page now\ndescribe the behaviour.\n\nAddresses #295\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T16:00:08Z",
          "tree_id": "605f3c44103d3507995d74830a778a8f1700e61e",
          "url": "https://github.com/endavis/opnsense-openapi/commit/45ceb4e5ddbcf26fefbea8698456bda2660bd774"
        },
        "date": 1798128054218,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 474.8717561002447,
            "unit": "iter/sec",
            "range": "stddev: 0.0002637253615211283",
            "extra": "mean: 2.1058317054108007 msec\nrounds: 499"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 245.66647539667082,
            "unit": "iter/sec",
            "range": "stddev: 0.0001205518017703779",
            "extra": "mean: 4.0705594785993 msec\nrounds: 257"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a19bf62b565a130378530174e248e0409aa81b88",
          "message": "refactor: move the docs server into its own module and limit what its proxy accepts (merges PR #319, addresses #286)\n\nThe Flask app behind serve-docs is now built by create_app(spec, client, settings) in\nopnsense_openapi.docs_server, so its routes are tested with Flask's test client and a mock\ntransport and carry no coverage exclusion. Flask stays an optional extra, imported inside the\nfactory, with the existing install hint when it is missing.\n\nThe proxy accepts a request only from the page the server serves:\n- Host is one the server was started for (localhost, 127.0.0.1, [::1], the bind host and\n  --allowed-host values, with the port); Origin, when present, is the server's own.\n- The page sends a random per-run token in the X-Docs-Token header; it is compared with\n  hmac.compare_digest and appears in neither a URL, a log line nor the command output.\n- Paths must be under /api/ after decoding and have no dot segment, also percent-encoded.\n- Only GET, POST, PUT, DELETE and PATCH are proxied; no Access-Control-* header is sent.\n- The page, the spec and the proxy answers are not framable and not readable cross-origin.\nRequests that fail get 403 (404 outside /api/, 405 for other methods) and never reach the client.\n\nThe served spec points \"Try it out\" at /proxy so that /proxy/api/... is called once, for bundled\nspecs (server .../api) and generated ones. Status, content type, repeated query parameters and\nthe body (JSON, form, empty) are passed through; cookies and hop-by-hop headers are not\nforwarded in either direction. An upstream connection error answers 502 with a short message.\n\nserve-docs gains --allow-remote and --allowed-host. A --host other than localhost or a loopback\naddress exits 1 unless --allow-remote is given.\n\nAddresses #286\n\nBREAKING CHANGE: serve-docs exits with status 1 when --host is not a loopback address unless\n--allow-remote is passed. The proxy no longer sends Access-Control-* headers, only accepts\nrequests from the page it serves (matching Host, Origin and token) and only forwards paths under\n/api/. Callers that used /proxy from another origin or from a script must request the page first\nand send its X-Docs-Token header from the same origin. The server URL in the served spec is now\nthe relative /proxy.\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T16:05:36Z",
          "tree_id": "705f88b5d922f390c1a0a5af488e11d127abeb1f",
          "url": "https://github.com/endavis/opnsense-openapi/commit/a19bf62b565a130378530174e248e0409aa81b88"
        },
        "date": 1798128381377,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 525.0491774185797,
            "unit": "iter/sec",
            "range": "stddev: 0.0014159336836898197",
            "extra": "mean: 1.904583500000001 msec\nrounds: 734"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 400.02098017579317,
            "unit": "iter/sec",
            "range": "stddev: 0.00005309227673917459",
            "extra": "mean: 2.4998688807785534 msec\nrounds: 411"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "d5950188f70dd472fa5a5390a145fcb888d72df7",
          "message": "feat: verify TLS certificates by default in every command (merges PR #320, addresses #288)\n\n* feat: verify TLS certificates by default in every command\n\nvalidate, serve-docs and build-client (when it detects the version from OPNSENSE_URL) now verify\nthe firewall's certificate, as OPNsenseClient does. One helper, opnsense_openapi.tls\n.resolve_verify_ssl, reads the setting for all of them: the --insecure option, then\nOPNSENSE_VERIFY_SSL (1, true, yes, on verify; 0, false, no, off do not; case-insensitive), then\nthe default of verifying. A value that is not recognised exits with status 1 and an error that\nnames the variable but not its value. A warning goes to stderr when verification is off.\n\nbuild-client has no built-in firewall address: without --version it needs OPNSENSE_URL.\nserve-docs skips version detection when OPNSENSE_URL is not set. setup contacts no firewall and\nhas no --insecure option.\n\nTrusting the firewall's certificate is documented as the alternative to turning verification\noff: SSL_CERT_FILE for the commands and an ssl.SSLContext on an injected httpx.Client for\nprograms, both checked against a local TLS server with a generated certificate. The README,\ndocs/usage, the examples and docs/examples say when verify_ssl=False or --insecure is\nappropriate, and the examples and the live test read the setting through the same helper.\nADR-0007 records the default.\n\nAddresses #288\n\nBREAKING CHANGE: validate, serve-docs and build-client verify TLS certificates by default;\nbefore, they did not unless OPNSENSE_VERIFY_SSL was exactly \"true\" (build-client ignored it).\nOPNSENSE_VERIFY_SSL=1, yes or on now verify, and a value that is not recognised is an error.\nMigration: for a self-signed or private-CA certificate, set SSL_CERT_FILE to a PEM file with the\ncertificate or its CA (preferred); or pass --insecure, or set OPNSENSE_VERIFY_SSL=false, to turn\nverification off. build-client without --version needs OPNSENSE_URL instead of probing\nhttps://opnsense.local.\n\nCo-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\n* test: read command help without colour codes in the TLS setting tests\n\nGitHub Actions turns colour on, and the codes split option names.\n\nAddresses #288\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\n---------\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T16:15:12Z",
          "tree_id": "468f67f83f53b28ea4a5e644ac5ab641620e8679",
          "url": "https://github.com/endavis/opnsense-openapi/commit/d5950188f70dd472fa5a5390a145fcb888d72df7"
        },
        "date": 1798128965330,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 545.0638319671833,
            "unit": "iter/sec",
            "range": "stddev: 0.000033853253436644984",
            "extra": "mean: 1.8346475061295335 msec\nrounds: 571"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 300.34986562273724,
            "unit": "iter/sec",
            "range": "stddev: 0.00007332473939165374",
            "extra": "mean: 3.329450465798036 msec\nrounds: 307"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "293dff7d6ed27973d229c0aba374aa8d51afede1",
          "message": "refactor: move the CLI's generation steps into their own module (merges PR #321, addresses #289)\n\nopnsense_openapi.pipeline holds the steps the commands share: download_source, generate_spec\n(parse the controllers and write the spec, reporting progress through two callbacks),\nmodels_dir_for and detect_firewall_version. generate and setup no longer repeat the parse and\ngenerate sequence, download, generate and setup call one download function, and build-client and\nserve-docs detect the firewall's version through one helper that closes its client. cli.py keeps\nthe Typer definitions and the output. The command line and its output are unchanged; validate\nstill builds its own client because it goes on to use it.\n\nThe --log-level help text now says the DEBUG variable must hold a true value (1, true, yes or\non), as setup_logging reads it, and that DEBUG=false keeps INFO.\n\nAddresses #289\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T16:19:00Z",
          "tree_id": "12dc60de38f13f1f86624c5f09fd1a05ed823967",
          "url": "https://github.com/endavis/opnsense-openapi/commit/293dff7d6ed27973d229c0aba374aa8d51afede1"
        },
        "date": 1798129188208,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 520.8135252790217,
            "unit": "iter/sec",
            "range": "stddev: 0.006454460896260017",
            "extra": "mean: 1.9200730231885932 msec\nrounds: 690"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 349.47757107556583,
            "unit": "iter/sec",
            "range": "stddev: 0.000031411715033216564",
            "extra": "mean: 2.8614139583331797 msec\nrounds: 360"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "3df2b23c10227c921e7146614356cc1bfa61b9b2",
          "message": "docs: replace the template's placeholder text in the user docs and examples (merges PR #322, addresses #297)\n\nThe CLI guide, usage guide, index, installation guide and README described the template\n(a greet command, Click, the just runner, a placeholder clone URL). They now describe this\npackage: every command with its options from --help, the client's get, post, call_endpoint,\ndescribe_endpoint, strict mode, version detection, errors, proxy, session and TLS use, and\ninstall steps with the PyPI name and this repository's URL.\n\nThe examples take a transport argument and accept --mock, which runs them against a pretend\nfirewall in examples/mock_firewall.py. tests/test_examples.py runs each one that way.\ntests/test_doc_cli_and_imports.py checks that each command and long option named in the user\ndocs exists, that cli.md lists every real option, and that opnsense_openapi imports in Python\nblocks work.\n\nAlso corrected: the clone URL in CONTRIBUTING.md, the coverage paragraph in CLAUDE.md and\nCONTRIBUTING.md (they now point at fail_under in pyproject.toml), the supported versions and\ncontact route in SECURITY.md, and the placeholder module names and just commands in\ndocs/deployment.\n\nAddresses #297\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T16:23:24Z",
          "tree_id": "84ebfa4ee7cc7d4705e3f25b4022cfb399b0a845",
          "url": "https://github.com/endavis/opnsense-openapi/commit/3df2b23c10227c921e7146614356cc1bfa61b9b2"
        },
        "date": 1798129449355,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 644.0119154032292,
            "unit": "iter/sec",
            "range": "stddev: 0.0012415383858677604",
            "extra": "mean: 1.552766301495958 msec\nrounds: 869"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 466.0339303477251,
            "unit": "iter/sec",
            "range": "stddev: 0.00004465594406528646",
            "extra": "mean: 2.1457665094339013 msec\nrounds: 477"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "27423fb401021cc5dd42f3488ecf98b75e0c4063",
          "message": "docs: describe the generator as it is in the architecture and heuristics pages (merges PR #324, addresses #298)\n\nRewrite docs/development/architecture.md and heuristics.md from the code: the\npipeline and the responsibility of each module, then each inference rule with\nits precedence and what marks a guess. Field types, the array rule, the\nwhole-word matching, __call actions, inferred methods and body keys, and\nquery and form parameters now match the generator. Line numbers, counts and\npercentages are gone, and the package docstring says the generator writes an\nOpenAPI specification.\n\nA new test checks that every module, function and extension the pages name\nexists, that the field-type table matches TYPE_MAP, and that the prose has no\nline numbers, percentages or counts.\n\nAddresses #298\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T16:38:57Z",
          "tree_id": "586da634d9d60db8ff0e2b94c7227877af8481ab",
          "url": "https://github.com/endavis/opnsense-openapi/commit/27423fb401021cc5dd42f3488ecf98b75e0c4063"
        },
        "date": 1798130411257,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 108.77636118976059,
            "unit": "iter/sec",
            "range": "stddev: 0.02126413590283788",
            "extra": "mean: 9.193173857466126 msec\nrounds: 442"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 249.53548003200916,
            "unit": "iter/sec",
            "range": "stddev: 0.00019298871357249867",
            "extra": "mean: 4.007446155038655 msec\nrounds: 258"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "034a84db6a300364a3c54386993dc441d52da46e",
          "message": "test: strengthen tests that could not fail and build a golden spec from parsed PHP (merges PR #325, addresses #302)\n\nMake the weak tests assert the behaviour they name: the model-directory\ngenerator test checks the item schema, field types and the search response\nreference; the response-inference test checks the paths, paging fields and path\nparameter parsed from PHP; the injected-session test checks the caller's auth\nand headers are kept; the spec path tests no longer sit behind `if`.\n\nAdd a second golden spec built from small PHP controllers, a grid class and\nmodel XML run through ControllerParser and OpenApiGenerator. It covers a\nmulti-word controller, path parameters, __call actions, an action with no\nvisibility keyword, inferred and isGet()/isPost() methods, body keys, query\nparameters, a grid search and option, required and ArrayField model types. The\nhand-built golden stays for the name heuristics. Updating a golden file now\nfails when CI or GITHUB_ACTIONS is set.\n\nAddresses #302\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Sonnet 5.5 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T16:43:38Z",
          "tree_id": "46b4b7b725da0f24ed4f1f1ba080d34c9eed9163",
          "url": "https://github.com/endavis/opnsense-openapi/commit/034a84db6a300364a3c54386993dc441d52da46e"
        },
        "date": 1798130680456,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 304.532353102023,
            "unit": "iter/sec",
            "range": "stddev: 0.00029546137142205247",
            "extra": "mean: 3.2837233542308875 msec\nrounds: 319"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 169.1648067035697,
            "unit": "iter/sec",
            "range": "stddev: 0.0004958179785619462",
            "extra": "mean: 5.91139504419685 msec\nrounds: 181"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "a0e950bec749e4b55462c8a4c75272cbd11d1ced",
          "message": "chore: make the template sync exclusions match the files that differ (merges PR #326, addresses #296)\n\nDrop the exclusions of files that match the configured template, so a template fix to them is\noffered again. Exclude the accepted-mutant list, which is project data. The list now explains\nthe edited files that are merged by hand instead of excluded.\n\nci.yml, its gate test and the CI page are the template's versions again. The tests that read the\nOPNsense source download it themselves through one shared fixture, so the separate download job\nis not needed.\n\n.claude/lsp-setup.md is the template's current file.\n\nAddresses #296\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T16:47:41Z",
          "tree_id": "c31d9596a144dc598d9db1b9dcc662573d073532",
          "url": "https://github.com/endavis/opnsense-openapi/commit/a0e950bec749e4b55462c8a4c75272cbd11d1ced"
        },
        "date": 1798130908457,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 427.72623279154095,
            "unit": "iter/sec",
            "range": "stddev: 0.005256422948379816",
            "extra": "mean: 2.3379440476997018 msec\nrounds: 587"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 345.2452922217498,
            "unit": "iter/sec",
            "range": "stddev: 0.000057940581846319136",
            "extra": "mean: 2.896491342618232 msec\nrounds: 359"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "2682360171047f314127ed560bafba773f505000",
          "message": "docs: fill in the code of conduct contact and the issue chooser links (merges PR #329, addresses #327)\n\nThe code of conduct names a contact address, and the issue chooser links to this repository's\nREADME. The Discussions link is gone because Discussions is turned off here.\n\nAddresses #327\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T17:23:15Z",
          "tree_id": "6550207c6bf4c767f6aa1f620b8bc4f496d79e68",
          "url": "https://github.com/endavis/opnsense-openapi/commit/2682360171047f314127ed560bafba773f505000"
        },
        "date": 1798133051863,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 342.75315718116786,
            "unit": "iter/sec",
            "range": "stddev: 0.00008289272656045667",
            "extra": "mean: 2.9175515354084203 msec\nrounds: 353"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 193.6367709768736,
            "unit": "iter/sec",
            "range": "stddev: 0.00008049909763549302",
            "extra": "mean: 5.1643083849990035 msec\nrounds: 200"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "650467a5ed8afdc21ca0be51b03d7812b44cf5bc",
          "message": "chore: declare click and rich in the dev extra (merges PR #330, addresses #328)\n\nThe tests and the doit tasks import both packages, which were installed only because other\npackages depend on them.\n\nAddresses #328\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T17:30:12Z",
          "tree_id": "1ca8754b07cfb2ffd51a8cf57a2228989b47995c",
          "url": "https://github.com/endavis/opnsense-openapi/commit/650467a5ed8afdc21ca0be51b03d7812b44cf5bc"
        },
        "date": 1798133479794,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 401.29175041088394,
            "unit": "iter/sec",
            "range": "stddev: 0.0008706343076421941",
            "extra": "mean: 2.491952548179963 msec\nrounds: 467"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 270.0600842642265,
            "unit": "iter/sec",
            "range": "stddev: 0.00006491854265247832",
            "extra": "mean: 3.7028796859205637 msec\nrounds: 277"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "5c4f88ff426a2595392631ae9ba6e19d1cff4301",
          "message": "chore: say whether credentials are set in the diagnose_api example (merges PR #332, addresses #331)\n\nThe header prints \"set\" or \"not set\" for the API key and the API secret, and names the variable\nto set when one is missing.\n\nAddresses #331\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sdvko6mXQXuc5ARrxf\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-24T17:38:19Z",
          "tree_id": "903409b309f451eecb880bd8621fd0d5cff11f69",
          "url": "https://github.com/endavis/opnsense-openapi/commit/5c4f88ff426a2595392631ae9ba6e19d1cff4301"
        },
        "date": 1798133944923,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 304.8165609839939,
            "unit": "iter/sec",
            "range": "stddev: 0.0003052489321563575",
            "extra": "mean: 3.2806616437500935 msec\nrounds: 320"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 179.45142166582647,
            "unit": "iter/sec",
            "range": "stddev: 0.00035417818738129627",
            "extra": "mean: 5.572538744564503 msec\nrounds: 184"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "52f5ea3e7090a1bd8f563a670527d2a44b6f3520",
          "message": "release: v0.10.0 (merges PR #333)\n\nchore: update changelog for v0.10.0",
          "timestamp": "2026-12-24T17:46:21Z",
          "tree_id": "938b281a9cce69f75a22779ac53f838a69d102c8",
          "url": "https://github.com/endavis/opnsense-openapi/commit/52f5ea3e7090a1bd8f563a670527d2a44b6f3520"
        },
        "date": 1798134447749,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 493.15134568575814,
            "unit": "iter/sec",
            "range": "stddev: 0.00007792470392084606",
            "extra": "mean: 2.0277750608374325 msec\nrounds: 526"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 289.57043225630883,
            "unit": "iter/sec",
            "range": "stddev: 0.0001819068242920433",
            "extra": "mean: 3.4533912603164723 msec\nrounds: 315"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "35d5964dee838522f649be7e6d226ecbf53b5890",
          "message": "chore: fix the type errors mypy 2.5.0 reports (merges PR #341, addresses #340)\n\nmypy 2.5.0 reports no-any-return where a name annotated in one statement\nis assigned an Any value in a later one. Annotate the value where it is\nassigned instead. No behavior change.\n\nAddresses #340\n\n\nClaude-Session: https://claude.ai/code/session_01NXu1sbaExLbYZ8mYcPB6iM\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-30T17:19:02Z",
          "tree_id": "b62005a7d93a5777c92cbe0dcc45e9d333b2aa43",
          "url": "https://github.com/endavis/opnsense-openapi/commit/35d5964dee838522f649be7e6d226ecbf53b5890"
        },
        "date": 1798651240946,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 497.00781930546884,
            "unit": "iter/sec",
            "range": "stddev: 0.0012120991695631178",
            "extra": "mean: 2.012040779151976 msec\nrounds: 566"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 339.5187986948467,
            "unit": "iter/sec",
            "range": "stddev: 0.0001796843381283685",
            "extra": "mean: 2.9453450113635147 msec\nrounds: 352"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "49699333+dependabot[bot]@users.noreply.github.com",
            "name": "dependabot[bot]",
            "username": "dependabot[bot]"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "80273eb54087ba2acf23312e02bb2483e74de015",
          "message": "chore(deps): bump pymdown-extensions from 13.1.2 to 14.0.1 (merges PR #338)\n\nBumps [pymdown-extensions](https://github.com/facelessuser/pymdown-extensions) from 13.1.2 to 14.0.1.\n- [Release notes](https://github.com/facelessuser/pymdown-extensions/releases)\n- [Commits](https://github.com/facelessuser/pymdown-extensions/compare/13.1.2...14.0.1)\n\n---\nupdated-dependencies:\n- dependency-name: pymdown-extensions\n  dependency-version: 14.0.1\n  dependency-type: direct:production\n  update-type: version-update:semver-major\n...\n\nSigned-off-by: dependabot[bot] <support@github.com>\nCo-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "timestamp": "2026-12-30T17:44:24Z",
          "tree_id": "b8a36e3ff39d46bffae5df51ed7419dfb813ce20",
          "url": "https://github.com/endavis/opnsense-openapi/commit/80273eb54087ba2acf23312e02bb2483e74de015"
        },
        "date": 1798652717070,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 344.92037032408206,
            "unit": "iter/sec",
            "range": "stddev: 0.00007377866576332028",
            "extra": "mean: 2.8992198954802664 msec\nrounds: 354"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 187.8230444786934,
            "unit": "iter/sec",
            "range": "stddev: 0.0004550152961874554",
            "extra": "mean: 5.3241603168318345 msec\nrounds: 202"
          }
        ]
      },
      {
        "commit": {
          "author": {
            "email": "6662995+endavis@users.noreply.github.com",
            "name": "Eric Davis",
            "username": "endavis"
          },
          "committer": {
            "email": "noreply@github.com",
            "name": "GitHub",
            "username": "web-flow"
          },
          "distinct": true,
          "id": "8d1d693ad4ac2c4ffe5babd494b3234582a7c081",
          "message": "chore: synchronize with pyproject-template 7accfe9 (merges PR #343, addresses #342)\n\n* chore: synchronize with pyproject-template b608c12\n\nSyncs the following template improvements:\n- endavis/pyproject-template#1552 (coverage gate for the package alone, set to 90 here)\n- endavis/pyproject-template#1556, endavis/pyproject-template#1572, endavis/pyproject-template#1575 (pull request check that the mutation run can start)\n- endavis/pyproject-template#1548, endavis/pyproject-template#1555 (mutation run reporting and per-process memory limit)\n- endavis/pyproject-template#1545 (time limit on every workflow job)\n- endavis/pyproject-template#1540, endavis/pyproject-template#1541 (CI coverage skip rule and concurrency groups)\n- endavis/pyproject-template#1549, endavis/pyproject-template#1550 (source distribution contents and wheel checks)\n- endavis/pyproject-template#1544 (version tags start with v)\n- endavis/pyproject-template#1554, endavis/pyproject-template#1569, endavis/pyproject-template#1573 (doc commands and imports are checked)\n- endavis/pyproject-template#1536, endavis/pyproject-template#1542, endavis/pyproject-template#1546, endavis/pyproject-template#1558 (command hook parsing)\n- endavis/pyproject-template#1560 (sonnet alias for the default subagent model)\n- endavis/pyproject-template#1535, endavis/pyproject-template#1537, endavis/pyproject-template#1538, endavis/pyproject-template#1539, endavis/pyproject-template#1543, endavis/pyproject-template#1551, endavis/pyproject-template#1565, endavis/pyproject-template#1567\n  (docs, griffe, drift check, typing and merge-pr updates)\n\nProject-specific parts: generate-matrix.yml gets job time limits, the sdist\nkeeps tests/, and the two deployment pages deleted upstream are kept.\n\nAddresses #342\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sezEfXfeaRf92E1WY9\n\n* chore: synchronize with pyproject-template 7accfe9\n\nAdds the six template commits made since b608c12:\n- endavis/pyproject-template#1577 (check the pull request author in dependabot auto-merge)\n- endavis/pyproject-template#1580 (manage the fork pull request approval policy)\n- endavis/pyproject-template#1581 (docs on handling outside pull requests)\n- endavis/pyproject-template#1584 (order of requests in the repo_settings_sync docs)\n- endavis/pyproject-template#1585, endavis/pyproject-template#1587 (settings file tests)\n\nAddresses #342\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01NXu1sezEfXfeaRf92E1WY9\n\n---------\n\nCo-authored-by: Claude Opus 5.6 <noreply@anthropic.com>",
          "timestamp": "2026-12-31T16:14:11Z",
          "tree_id": "9256ec30354440b85ebbe3ec4de5ec4af9286c7e",
          "url": "https://github.com/endavis/opnsense-openapi/commit/8d1d693ad4ac2c4ffe5babd494b3234582a7c081"
        },
        "date": 1798733704802,
        "tool": "pytest",
        "benches": [
          {
            "name": "tests/benchmarks/test_bench_generator.py::test_bench_generate_spec",
            "value": 309.44693036962536,
            "unit": "iter/sec",
            "range": "stddev: 0.00009515276433295272",
            "extra": "mean: 3.231571884734901 msec\nrounds: 321"
          },
          {
            "name": "tests/benchmarks/test_bench_parser.py::test_bench_parse_directory",
            "value": 172.27339867766912,
            "unit": "iter/sec",
            "range": "stddev: 0.0008570200483879423",
            "extra": "mean: 5.8047267173909 msec\nrounds: 184"
          }
        ]
      }
    ]
  }
}