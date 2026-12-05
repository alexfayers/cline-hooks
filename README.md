# Repository Coverage

[Full report](https://htmlpreview.github.io/?https://github.com/fayers-ai/hooks/blob/python-coverage-comment-action-data/htmlcov/index.html)

| Name                                                    |    Stmts |     Miss |   Branch |   BrPart |   Cover |   Missing |
|-------------------------------------------------------- | -------: | -------: | -------: | -------: | ------: | --------: |
| src/cline\_hooks/\_\_init\_\_.py                        |        0 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/\_\_main\_\_.py                        |       38 |       19 |       12 |        2 |     46% |22, 35-45, 50-58, 62 |
| src/cline\_hooks/\_main.py                              |      284 |       26 |       70 |       10 |     89% |185, 265-267, 284, 336-337, 381-\>386, 413, 428-434, 437-440, 448-454, 458-462 |
| src/cline\_hooks/config.py                              |       10 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/core/\_\_init\_\_.py                   |        0 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/core/frontend.py                       |       54 |        0 |       10 |        1 |     98% | 154-\>156 |
| src/cline\_hooks/core/frontends.py                      |       21 |        2 |        4 |        1 |     88% |     42-43 |
| src/cline\_hooks/core/git.py                            |       15 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/core/hook\_kwargs.py                   |       49 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/core/install.py                        |      160 |        4 |       56 |        3 |     97% |244, 304-305, 314 |
| src/cline\_hooks/core/models.py                         |      142 |        5 |       10 |        1 |     96% |101-103, 207-208 |
| src/cline\_hooks/core/outcome.py                        |       38 |        0 |        4 |        0 |    100% |           |
| src/cline\_hooks/core/parameters.py                     |       93 |        0 |        6 |        0 |    100% |           |
| src/cline\_hooks/core/payload.py                        |      147 |        2 |       38 |        2 |     98% |  169, 363 |
| src/cline\_hooks/core/plugin.py                         |      245 |        6 |       64 |        3 |     97% |144-\>146, 209, 211, 439-442 |
| src/cline\_hooks/core/protocol.py                       |       93 |        3 |        8 |        1 |     96% |196, 267-268 |
| src/cline\_hooks/core/registry.py                       |       15 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/core/response.py                       |       38 |        0 |       12 |        0 |    100% |           |
| src/cline\_hooks/core/state.py                          |      163 |        2 |       36 |        2 |     98% |  166, 170 |
| src/cline\_hooks/core/timing.py                         |        5 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/core/transcript.py                     |       42 |        1 |        4 |        1 |     96% |74, 159-\>156 |
| src/cline\_hooks/core/user\_install.py                  |       25 |        0 |        4 |        0 |    100% |           |
| src/cline\_hooks/core/vocabulary.py                     |       55 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/\_\_init\_\_.py              |        0 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/antigravity/\_\_init\_\_.py  |        3 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/antigravity/install.py       |       21 |        0 |        4 |        0 |    100% |           |
| src/cline\_hooks/frontends/antigravity/models.py        |       30 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/antigravity/protocol.py      |       67 |        0 |       16 |        0 |    100% |           |
| src/cline\_hooks/frontends/antigravity/transcript.py    |       34 |        0 |        8 |        0 |    100% |           |
| src/cline\_hooks/frontends/claude\_code/\_\_init\_\_.py |        3 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/claude\_code/install.py      |       10 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/claude\_code/models.py       |       50 |        0 |        8 |        0 |    100% |           |
| src/cline\_hooks/frontends/claude\_code/protocol.py     |       70 |        2 |       16 |        2 |     95% |144, 156-\>158, 192 |
| src/cline\_hooks/frontends/claude\_code/transcript.py   |      156 |       10 |       60 |        8 |     92% |102, 105-106, 185, 188, 222, 281, 287, 333, 336 |
| src/cline\_hooks/frontends/codex/\_\_init\_\_.py        |        3 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/codex/install.py             |       10 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/codex/protocol.py            |       17 |        2 |        0 |        0 |     88% |    52, 56 |
| src/cline\_hooks/frontends/kiro/\_\_init\_\_.py         |        3 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/kiro/install.py              |       19 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/frontends/kiro/models.py               |       17 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/kiro/protocol.py             |       30 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/frontends/opencode/\_\_init\_\_.py     |        3 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/opencode/install.py          |       19 |        0 |        4 |        0 |    100% |           |
| src/cline\_hooks/frontends/opencode/models.py           |       75 |        0 |       24 |        2 |     98% |94-\>106, 106-\>108 |
| src/cline\_hooks/frontends/opencode/protocol.py         |       42 |        1 |        2 |        0 |     98% |       120 |
| src/cline\_hooks/frontends/pi/\_\_init\_\_.py           |        3 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/pi/install.py                |       16 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/frontends/pi/models.py                 |       66 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/frontends/pi/protocol.py               |       40 |        1 |        4 |        1 |     95% |       118 |
| src/cline\_hooks/frontends/pi/transcript.py             |       58 |        2 |       18 |        3 |     93% |85-\>80, 106, 115 |
| src/cline\_hooks/handlers/\_\_init\_\_.py               |        0 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/handlers/ai\_tells.py                  |        8 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/handlers/changed\_paths.py             |       29 |        2 |        6 |        0 |     94% |     35-36 |
| src/cline\_hooks/handlers/commands.py                   |      449 |       24 |      220 |       20 |     93% |122, 127-\>125, 143-144, 146-147, 152, 159-161, 184-187, 192-195, 474, 489, 543, 578, 580, 681, 685, 732, 739-\>737, 741-\>737, 743-\>737, 744-\>743 |
| src/cline\_hooks/handlers/context\_nudge.py             |       13 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/handlers/git\_context.py               |       45 |        1 |       12 |        1 |     96% |        60 |
| src/cline\_hooks/handlers/herdr\_guard.py               |       79 |        1 |       24 |        1 |     98% |        84 |
| src/cline\_hooks/handlers/other\_agents.py              |       26 |        0 |        6 |        0 |    100% |           |
| src/cline\_hooks/handlers/post\_tool\_use.py            |       51 |        2 |       14 |        2 |     94% |   57, 134 |
| src/cline\_hooks/handlers/pre\_compact.py               |       14 |        1 |        2 |        1 |     88% |        22 |
| src/cline\_hooks/handlers/pre\_tool\_use.py             |       77 |        7 |       22 |        3 |     90% |114-116, 197, 212, 217-218 |
| src/cline\_hooks/handlers/push\_guard.py                |       19 |        0 |       12 |        0 |    100% |           |
| src/cline\_hooks/handlers/search\_scope.py              |      272 |        4 |      104 |        2 |     98% |408, 424-425, 570 |
| src/cline\_hooks/handlers/stop.py                       |       47 |        0 |       14 |        0 |    100% |           |
| src/cline\_hooks/handlers/task\_lifecycle.py            |       79 |        1 |       14 |        1 |     98% |       162 |
| src/cline\_hooks/handlers/user\_prompt.py               |       31 |        0 |        8 |        0 |    100% |           |
| src/cline\_hooks/plugins/\_\_init\_\_.py                |        0 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/plugins/agent\_worktree.py             |       33 |        1 |       10 |        1 |     95% |        22 |
| src/cline\_hooks/plugins/bash\_timeout.py               |       16 |        0 |        4 |        0 |    100% |           |
| src/cline\_hooks/plugins/build\_redirect.py             |       54 |        3 |       10 |        0 |     95% |     94-96 |
| src/cline\_hooks/plugins/build\_tools.py                |       51 |        4 |       16 |        0 |     94% | 30, 60-62 |
| src/cline\_hooks/plugins/checkout\_lock.py              |      127 |        7 |       40 |        4 |     93% |73-74, 129, 130-\>125, 132, 148-149, 154 |
| src/cline\_hooks/plugins/command\_rules.py              |      231 |        7 |       92 |        5 |     96% |34-\>28, 163, 234, 297, 332-333, 356, 422 |
| src/cline\_hooks/plugins/context\_usage.py              |      103 |        1 |       40 |        1 |     99% |       221 |
| src/cline\_hooks/plugins/delegation.py                  |       88 |        2 |       40 |        2 |     97% |  165, 197 |
| src/cline\_hooks/plugins/ecosystem.py                   |       52 |        1 |       14 |        1 |     97% |44, 137-\>139 |
| src/cline\_hooks/plugins/file\_structure.py             |       39 |        5 |       12 |        2 |     86% |58, 63, 67-69 |
| src/cline\_hooks/plugins/fixup\_guard.py                |       57 |        3 |       16 |        1 |     95% | 37, 59-60 |
| src/cline\_hooks/plugins/fork\_guard.py                 |       41 |        2 |       14 |        2 |     93% |    42, 67 |
| src/cline\_hooks/plugins/fork\_watch.py                 |       50 |        3 |       16 |        1 |     94% | 35-36, 42 |
| src/cline\_hooks/plugins/handback\_rescue.py            |       22 |        0 |        8 |        0 |    100% |           |
| src/cline\_hooks/plugins/handoff\_ack.py                |      143 |        3 |       56 |        2 |     97% |68, 73-74, 275-\>277 |
| src/cline\_hooks/plugins/managed\_files.py              |       52 |        4 |       14 |        0 |     94% |20, 32, 47-48 |
| src/cline\_hooks/plugins/nudges.py                      |      224 |       10 |       88 |        5 |     94% |256-262, 277, 408-\>410, 433, 440-\>446, 505 |
| src/cline\_hooks/plugins/persistence.py                 |       37 |        1 |       14 |        1 |     96% |        70 |
| src/cline\_hooks/plugins/plan\_handoff.py               |       68 |        1 |       28 |        2 |     97% |150, 159-\>161 |
| src/cline\_hooks/plugins/research.py                    |      110 |        6 |       34 |        3 |     94% |129, 158-160, 219, 269-\>271, 276 |
| src/cline\_hooks/plugins/session\_context.py            |       19 |        0 |        4 |        0 |    100% |           |
| src/cline\_hooks/plugins/shell\_guards.py               |       64 |        2 |       18 |        0 |     98% |     72-73 |
| src/cline\_hooks/plugins/skill\_guard.py                |       94 |        3 |       26 |        1 |     97% | 91, 96-97 |
| src/cline\_hooks/plugins/startup\_blocks.py             |       81 |        1 |       20 |        0 |     99% |       145 |
| src/cline\_hooks/plugins/tool\_guards.py                |      100 |        3 |       40 |        1 |     97% |126-127, 169 |
| src/cline\_hooks/plugins/tool\_usage.py                 |       70 |        1 |       16 |        0 |     99% |        42 |
| src/cline\_hooks/plugins/tracking.py                    |       48 |        1 |       28 |        2 |     96% |41-\>exit, 101 |
| src/cline\_hooks/server.py                              |      434 |      341 |      104 |        0 |     17% |105-106, 123-136, 145-151, 160-166, 175-195, 199-200, 209-214, 223-240, 249-280, 285-299, 308-311, 318-331, 335-343, 347-358, 361, 365-389, 392-418, 421-422, 425-438, 447-453, 462-472, 481-493, 502-526, 538-544, 553-554, 566, 570-571, 575-578, 590-606, 615-624, 637-664, 673-684 |
| src/cline\_hooks/settings.py                            |       85 |        2 |       12 |        0 |     98% |    65, 84 |
| src/cline\_hooks/state/\_\_init\_\_.py                  |        0 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/state/agents.py                        |       24 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/state/config\_file.py                  |       11 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/state/disabled\_plugins.py             |       27 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/state/finished.py                      |       39 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/state/jsonfile.py                      |       33 |        0 |        6 |        0 |    100% |           |
| src/cline\_hooks/state/memory.py                        |       33 |        0 |        2 |        0 |    100% |           |
| src/cline\_hooks/state/names.py                         |       15 |       15 |        0 |        0 |      0% |      7-28 |
| src/cline\_hooks/state/paths.py                         |       12 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/state/retrospective.py                 |       30 |        0 |        4 |        0 |    100% |           |
| src/cline\_hooks/state/skills.py                        |       94 |        3 |       28 |        1 |     97% |150, 155-156 |
| src/cline\_hooks/state/store.py                         |       62 |        0 |       18 |        0 |    100% |           |
| src/cline\_hooks/state/tool\_paths.py                   |       26 |        0 |        8 |        0 |    100% |           |
| src/cline\_hooks/state/tool\_usage.py                   |       20 |        0 |        0 |        0 |    100% |           |
| src/cline\_hooks/state/workspace.py                     |       23 |        0 |        4 |        0 |    100% |           |
| src/cline\_hooks/uninstall.py                           |       34 |        2 |       10 |        1 |     93% |     51-52 |
| **TOTAL**                                               | **6912** |  **569** | **1890** |  **113** | **91%** |           |


## Setup coverage badge

Below are examples of the badges you can use in your main branch `README` file.

### Direct image

[![Coverage badge](https://raw.githubusercontent.com/fayers-ai/hooks/python-coverage-comment-action-data/badge.svg)](https://htmlpreview.github.io/?https://github.com/fayers-ai/hooks/blob/python-coverage-comment-action-data/htmlcov/index.html)

This is the one to use if your repository is private or if you don't want to customize anything.

### [Shields.io](https://shields.io) Json Endpoint

[![Coverage badge](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/fayers-ai/hooks/python-coverage-comment-action-data/endpoint.json)](https://htmlpreview.github.io/?https://github.com/fayers-ai/hooks/blob/python-coverage-comment-action-data/htmlcov/index.html)

Using this one will allow you to [customize](https://shields.io/endpoint) the look of your badge.
It won't work with private repositories. It won't be refreshed more than once per five minutes.

### [Shields.io](https://shields.io) Dynamic Badge

[![Coverage badge](https://img.shields.io/badge/dynamic/json?color=brightgreen&label=coverage&query=%24.message&url=https%3A%2F%2Fraw.githubusercontent.com%2Ffayers-ai%2Fhooks%2Fpython-coverage-comment-action-data%2Fendpoint.json)](https://htmlpreview.github.io/?https://github.com/fayers-ai/hooks/blob/python-coverage-comment-action-data/htmlcov/index.html)

This one will always be the same color. It won't work for private repos. I'm not even sure why we included it.

## What is that?

This branch is part of the
[python-coverage-comment-action](https://github.com/marketplace/actions/python-coverage-comment)
GitHub Action. All the files in this branch are automatically generated and may be
overwritten at any moment.