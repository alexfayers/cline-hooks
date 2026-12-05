# Changelog

## [0.12.0](https://github.com/fayers-ai/hooks/compare/v0.11.0...v0.12.0) (2026-12-05)


### Features

* **guards:** flag AI-tell words in edits, commit messages and replies ([#411](https://github.com/fayers-ai/hooks/issues/411)) ([3116811](https://github.com/fayers-ai/hooks/commit/3116811b53fb3e73902f7142a9116c22bf43fe8c))
* **nudges:** nudge an untitled session to set a title ([#407](https://github.com/fayers-ai/hooks/issues/407)) ([eebb4f0](https://github.com/fayers-ai/hooks/commit/eebb4f07d47c78f8fbe3bd58e8b636be28b12992))
* **nudges:** nudge the lead when every running subagent has stopped ([#410](https://github.com/fayers-ai/hooks/issues/410)) ([d199b39](https://github.com/fayers-ai/hooks/commit/d199b395231aff7d1f917f7e895f044dbb5b1383))
* **nudges:** nudge when a turn ends on a question without the ask tool ([#406](https://github.com/fayers-ai/hooks/issues/406)) ([7e29e3a](https://github.com/fayers-ai/hooks/commit/7e29e3ab7671aa9e083f03f04b8c3e5b1d65afc8))
* **session-context:** list the other running agents at session start ([#404](https://github.com/fayers-ai/hooks/issues/404)) ([ce96fce](https://github.com/fayers-ai/hooks/commit/ce96fceff6ea8e3ee3b2271022dcad2a59455923))
* **state:** a teammate's Stop marks it finished and its next prompt revives it ([#424](https://github.com/fayers-ai/hooks/issues/424)) ([0e1a974](https://github.com/fayers-ai/hooks/commit/0e1a974616e00e9964fa147a42c849827107aecb))
* **state:** let a plugin state store opt out of context anchors ([#420](https://github.com/fayers-ai/hooks/issues/420)) ([3d7eff5](https://github.com/fayers-ai/hooks/commit/3d7eff58982ba5876334539b26722e358c88d51f))
* **state:** version the shared store and prune entries untouched for 30 days ([#425](https://github.com/fayers-ai/hooks/issues/425)) ([6bd0452](https://github.com/fayers-ai/hooks/commit/6bd04529a996ffcef75823af0efe2a9225b9813f))
* **tracking:** count a pi fork call as a fixed role code, not spawn_agent ([#405](https://github.com/fayers-ai/hooks/issues/405)) ([e494fa5](https://github.com/fayers-ai/hooks/commit/e494fa54baa1d5534fbaf84c3ffd4ab59e265143))


### Bug Fixes

* **background-watch:** allow # in a bounded watch target ([#391](https://github.com/fayers-ai/hooks/issues/391)) ([1ab8a18](https://github.com/fayers-ai/hooks/commit/1ab8a18a60e0231704301bd44a03b97959cd135e))
* **command-rules:** allow standalone cat, head and tail ([#413](https://github.com/fayers-ai/hooks/issues/413)) ([dc5a61e](https://github.com/fayers-ai/hooks/commit/dc5a61e2dfcd481db2e12a537f6bb78d04efe234))
* **commands:** check commands in lines bashlex cannot parse ([#397](https://github.com/fayers-ai/hooks/issues/397)) ([9bbd9ff](https://github.com/fayers-ai/hooks/commit/9bbd9ff67ae8b129efd3b7d012f32e6e36ebfc34))
* **commands:** keep each command's name as typed ([#392](https://github.com/fayers-ai/hooks/issues/392)) ([6ae04a3](https://github.com/fayers-ai/hooks/commit/6ae04a3ec967c2f564240779b440f020b8f71312))
* **fork-watch:** block a fork's unbounded watch with how to wait instead of detaching it ([#409](https://github.com/fayers-ai/hooks/issues/409)) ([3cb1e97](https://github.com/fayers-ai/hooks/commit/3cb1e972443c711eb35801dd77bfb49d768af1da))
* **frontends:** read Kiro and Antigravity fields the nudges and edit guards missed ([#412](https://github.com/fayers-ai/hooks/issues/412)) ([c637826](https://github.com/fayers-ai/hooks/commit/c6378261af35756da6285ca8b28cafc9bed2a86c))
* **paths:** drop the old-path copy and platformdirs ([#396](https://github.com/fayers-ai/hooks/issues/396)) ([9f7e611](https://github.com/fayers-ai/hooks/commit/9f7e6116cedf5f87ae29a7c27016867a1782cb33))
* **payload:** read Claude Code Bash stdout as the PostToolUse result ([#408](https://github.com/fayers-ai/hooks/issues/408)) ([ea6c3b9](https://github.com/fayers-ai/hooks/commit/ea6c3b95b94a4b38495c0a179d64fd8e418b7ec8))
* **persistence:** name the failed tool and skip guard stops in the failure note ([#400](https://github.com/fayers-ai/hooks/issues/400)) ([bdf6f36](https://github.com/fayers-ai/hooks/commit/bdf6f36fdc0b01a9b523d1bab5433104ee461482))
* **state:** expire a live subagent that goes silent ([#417](https://github.com/fayers-ai/hooks/issues/417)) ([542309f](https://github.com/fayers-ai/hooks/commit/542309fd6e7d22aceaebd018e4fa55f03aa5c3b7))


### Performance Improvements

* **just:** run checks at low priority ([#415](https://github.com/fayers-ai/hooks/issues/415)) ([347bcb0](https://github.com/fayers-ai/hooks/commit/347bcb0c95f2360b8fc271b02d09875c18dd9836))


### Miscellaneous Chores

* **deps:** update all non-major dependencies ([#423](https://github.com/fayers-ai/hooks/issues/423)) ([6e65651](https://github.com/fayers-ai/hooks/commit/6e656518cfd68124cf7d70a8211ebe0eefe5b3ec))

## [0.11.0](https://github.com/fayers-ai/hooks/compare/v0.10.0...v0.11.0) (2026-12-04)


### Features

* export the settings schema and config path for llm-prompts settings ([#389](https://github.com/fayers-ai/hooks/issues/389)) ([2341cce](https://github.com/fayers-ai/hooks/commit/2341ccecf42cbb5d160033ead2f66f76af1c0f1a))
* say how to recover when a plugin or the hook fails at start ([#387](https://github.com/fayers-ai/hooks/issues/387)) ([a49ff0f](https://github.com/fayers-ai/hooks/commit/a49ff0f2770e6d0e5e056739eb0ce79510990390))

#### core

* pass the raw tool name to plugins ([#384](https://github.com/fayers-ai/hooks/issues/384)) ([c5b31c3](https://github.com/fayers-ai/hooks/commit/c5b31c3dbe06417d49c31e6fa5260e449e1e43e4))

#### pi

* render blocked agent_end hook messages as one muted line ([#360](https://github.com/fayers-ai/hooks/issues/360)) ([eb45fe1](https://github.com/fayers-ai/hooks/commit/eb45fe17000ef1737448410d46f785a2f577bd25))


### Bug Fixes

* keep a bounded or help watch in a fork's foreground ([#388](https://github.com/fayers-ai/hooks/issues/388)) ([5bb6262](https://github.com/fayers-ai/hooks/commit/5bb62620e717d77b2783ce542203d7b6981a8d2d))
* name the tool or command to use in block messages ([#358](https://github.com/fayers-ai/hooks/issues/358)) ([cbc877b](https://github.com/fayers-ai/hooks/commit/cbc877bb61c314429589b0dc7bfae8eee240fce7))

#### gate

* measure Claude MultiEdit edits ([#353](https://github.com/fayers-ai/hooks/issues/353)) ([d4c4b60](https://github.com/fayers-ai/hooks/commit/d4c4b60b626277c668c14e8fcba9f82268cdefe1))

#### pi

* map fork_resume to spawn_agent ([#382](https://github.com/fayers-ai/hooks/issues/382)) ([252797b](https://github.com/fayers-ai/hooks/commit/252797b12b80d3506ff315c662ff4648ae98d1b2))
* say compact_now, not hand off, in context and plan notices ([#350](https://github.com/fayers-ai/hooks/issues/350)) ([b165fbf](https://github.com/fayers-ai/hooks/commit/b165fbfe109bb2b95835b0a374f47fe6dcfbd90e))


### Miscellaneous Chores

* stop passing PROJECTS_TOKEN to the dependencies workflow ([#351](https://github.com/fayers-ai/hooks/issues/351)) ([a2d41e1](https://github.com/fayers-ai/hooks/commit/a2d41e171c3a696e054e660cf78a68f1e8c9289b))

#### deps

* update all non-major dependencies ([#377](https://github.com/fayers-ai/hooks/issues/377)) ([c8b8e15](https://github.com/fayers-ai/hooks/commit/c8b8e15c1e9e7158a7abef16405882e0e4a9665b))
* update all non-major dependencies ([#379](https://github.com/fayers-ai/hooks/issues/379)) ([bfb15cb](https://github.com/fayers-ai/hooks/commit/bfb15cb5cbeed08235d1cc370192585d9bddd019))

#### lint

* drop the stale git_context ruff ignore ([#378](https://github.com/fayers-ai/hooks/issues/378)) ([8a83f2a](https://github.com/fayers-ai/hooks/commit/8a83f2a459e49aa1c8a13ca72071d42ea9be3c20))

## [0.10.0](https://github.com/fayers-ai/hooks/compare/v0.9.0...v0.10.0) (2026-12-02)


### Features

* hide the CONTEXT STATUS note until action is needed ([#347](https://github.com/fayers-ai/hooks/issues/347)) ([0a4934f](https://github.com/fayers-ai/hooks/commit/0a4934f66156dba72ef4c7179c256a5e2253b2bf))
* move the remaining env settings into config.toml ([#345](https://github.com/fayers-ai/hooks/issues/345)) ([7a62166](https://github.com/fayers-ai/hooks/commit/7a62166e95633be8bd859832cb8782e2ded1c23f))
* read settings from config.toml via pydantic-settings ([#341](https://github.com/fayers-ai/hooks/issues/341)) ([7755b8f](https://github.com/fayers-ai/hooks/commit/7755b8fef1eeed46b2bc44992f73171fcd6bdb88))


### Bug Fixes

* keep the replaced text in the SEARCH part of Claude Code, Kiro and Antigravity edits ([#344](https://github.com/fayers-ai/hooks/issues/344)) ([e481116](https://github.com/fayers-ai/hooks/commit/e4811160f3a7a4942be9e465cddc7fb0a21f143f))
* limit the standalone echo check to top-level shell calls that print to the terminal ([#338](https://github.com/fayers-ai/hooks/issues/338)) ([164d7f3](https://github.com/fayers-ai/hooks/commit/164d7f3089bac37b4b9106b06b8d5ef5c71af6e3))
* reread the settings for each hook server request ([#343](https://github.com/fayers-ai/hooks/issues/343)) ([5f1e251](https://github.com/fayers-ai/hooks/commit/5f1e25163bd4545a69a371acd5a39844538950a1))

#### ci

* pass the org app secrets to release dispatch ([#363](https://github.com/fayers-ai/hooks/issues/363)) ([1802634](https://github.com/fayers-ai/hooks/commit/1802634ad3ad8e8e2829abcd47673e7fce4bf2c0))


### Miscellaneous Chores

* sync shared files from ci ([#348](https://github.com/fayers-ai/hooks/issues/348)) ([109fd97](https://github.com/fayers-ai/hooks/commit/109fd9728afc77297b4765668eeafe615afd9586))
* sync shared files from ci ([#354](https://github.com/fayers-ai/hooks/issues/354)) ([ce0f87d](https://github.com/fayers-ai/hooks/commit/ce0f87d461e7e77776520ec764da05a32ab56930))
* sync shared files from ci ([#361](https://github.com/fayers-ai/hooks/issues/361)) ([8c27fa9](https://github.com/fayers-ai/hooks/commit/8c27fa95436bbd63e1f7066a147707cc2b31fa75))
* sync shared files from ci ([#364](https://github.com/fayers-ai/hooks/issues/364)) ([686b1e3](https://github.com/fayers-ai/hooks/commit/686b1e3b91ffcfd2d2a0a4d4bdf29d94c3707ab0))
* sync shared files from llm-prompts-ci ([#339](https://github.com/fayers-ai/hooks/issues/339)) ([a982825](https://github.com/fayers-ai/hooks/commit/a982825ca5288c027c89e82a30870144a708564b))

#### deps

* update all non-major dependencies ([#337](https://github.com/fayers-ai/hooks/issues/337)) ([f8436d2](https://github.com/fayers-ai/hooks/commit/f8436d24932252806aa54c29f8548b52702048c2))

## [0.9.0](https://github.com/alexfayers/cline-hooks/compare/v0.8.0...v0.9.0) (2026-12-01)


### Features

* move the state folder to ~/.local/state ([#328](https://github.com/alexfayers/cline-hooks/issues/328)) ([c6c6792](https://github.com/alexfayers/cline-hooks/commit/c6c6792adc5a7b0d3aa944f8c46ec38a689bc280))
* read the server switch from config.toml ([#327](https://github.com/alexfayers/cline-hooks/issues/327)) ([036d24b](https://github.com/alexfayers/cline-hooks/commit/036d24bb3ff65366cf49210cdfb9aafaf5aff74e))
* report the paths each pi shell call changed to post-call plugins ([#312](https://github.com/alexfayers/cline-hooks/issues/312)) ([7fd244d](https://github.com/alexfayers/cline-hooks/commit/7fd244d3e0e450203e8c4f1c6ce729472380ea15))


### Bug Fixes

* check the TS bridge values against the Python protocol ([#323](https://github.com/alexfayers/cline-hooks/issues/323)) ([37076e7](https://github.com/alexfayers/cline-hooks/commit/37076e77d8fa54e3ace04114dea482c640119665))
* fall back to the state folder for the hook socket ([#326](https://github.com/alexfayers/cline-hooks/issues/326)) ([27510e7](https://github.com/alexfayers/cline-hooks/commit/27510e705a69d8c59770f79f3ca6d8cabff69bdf))
* make served hook calls behave like in-process calls ([#317](https://github.com/alexfayers/cline-hooks/issues/317)) ([3dac288](https://github.com/alexfayers/cline-hooks/commit/3dac288a3637f1059511d38fe42a82acc48a2ec7))


### Miscellaneous Chores

* sync shared files from llm-prompts-ci ([#313](https://github.com/alexfayers/cline-hooks/issues/313)) ([5c8194a](https://github.com/alexfayers/cline-hooks/commit/5c8194a092a45ce7ceb6b6c01699373910f9d678))
* sync shared files from llm-prompts-ci ([#318](https://github.com/alexfayers/cline-hooks/issues/318)) ([eb7f6a0](https://github.com/alexfayers/cline-hooks/commit/eb7f6a0738270d233437fa4788a9dabf361811eb))
* sync shared files from llm-prompts-ci ([#330](https://github.com/alexfayers/cline-hooks/issues/330)) ([e7319a0](https://github.com/alexfayers/cline-hooks/commit/e7319a047bc5ff561b7948f92bf1bf06b2af8e8d))
* sync shared files from llm-prompts-ci ([#332](https://github.com/alexfayers/cline-hooks/issues/332)) ([ad218f2](https://github.com/alexfayers/cline-hooks/commit/ad218f25bfad0165c601db4e8c98babd461fcf6c))

## [0.8.0](https://github.com/alexfayers/cline-hooks/compare/v0.7.1...v0.8.0) (2026-11-30)


### Features

* record per-session usage counts and add session_counts ([#283](https://github.com/alexfayers/cline-hooks/issues/283)) ([8b1c41b](https://github.com/alexfayers/cline-hooks/commit/8b1c41b02b3d9b3bd56f6cc4cae6ddec9c1f0b53))
* suggest checkpoint rewind before compacting in pi's exhausted-context note ([#284](https://github.com/alexfayers/cline-hooks/issues/284)) ([e6c0abe](https://github.com/alexfayers/cline-hooks/commit/e6c0abeefce2bcf06410efa217341cf0f9888f14))
* thin cline-hook client behind CLINE_HOOKS_SERVER ([#294](https://github.com/alexfayers/cline-hooks/issues/294)) ([a68a925](https://github.com/alexfayers/cline-hooks/commit/a68a9259758027e6527dc1440209a3efb8308a52))


### Bug Fixes

* **build-tools:** send the build-failure notice only for build commands ([#296](https://github.com/alexfayers/cline-hooks/issues/296)) ([db15371](https://github.com/alexfayers/cline-hooks/commit/db153716b907f2736887dcacd2dfcd3fdc47842f))
* show the build-failure notice when the build tool call fails ([#298](https://github.com/alexfayers/cline-hooks/issues/298)) ([a2350b6](https://github.com/alexfayers/cline-hooks/commit/a2350b6c308d69760c0ef13fd63420eaf17eb367))


### Miscellaneous Chores

* **deps:** lock file maintenance ([#303](https://github.com/alexfayers/cline-hooks/issues/303)) ([1ab212e](https://github.com/alexfayers/cline-hooks/commit/1ab212ec1f0c616c3cd58de6b25f5815e1899556))
* sync shared files from llm-prompts-ci ([#287](https://github.com/alexfayers/cline-hooks/issues/287)) ([03fef10](https://github.com/alexfayers/cline-hooks/commit/03fef1034ba2ead22b2918755d36266137ad2227))
* sync shared files from llm-prompts-ci ([#299](https://github.com/alexfayers/cline-hooks/issues/299)) ([d368b54](https://github.com/alexfayers/cline-hooks/commit/d368b5470f5c5be14d68264368c2d05dd05dd7ad))
* sync shared files from llm-prompts-ci ([#300](https://github.com/alexfayers/cline-hooks/issues/300)) ([a3c33ba](https://github.com/alexfayers/cline-hooks/commit/a3c33bac37b21752ce0a5b1db978443463fd4174))
* sync shared files from llm-prompts-ci ([#304](https://github.com/alexfayers/cline-hooks/issues/304)) ([084bcf7](https://github.com/alexfayers/cline-hooks/commit/084bcf7a51eeb4a42f8311f7e3df5c1f93c9ca23))
* sync shared files from llm-prompts-ci ([#306](https://github.com/alexfayers/cline-hooks/issues/306)) ([cf24c50](https://github.com/alexfayers/cline-hooks/commit/cf24c50fb96fb11ee6fbb9ebf98ce1b1cee137a4))
* sync shared files from llm-prompts-ci ([#307](https://github.com/alexfayers/cline-hooks/issues/307)) ([35d447d](https://github.com/alexfayers/cline-hooks/commit/35d447d797bb032ea2be4e6defebcfdec6358100))

## [0.7.1](https://github.com/alexfayers/cline-hooks/compare/v0.7.0...v0.7.1) (2026-11-29)


### Miscellaneous Chores

* **deps:** update all non-major dependencies ([#279](https://github.com/alexfayers/cline-hooks/issues/279)) ([f130dd0](https://github.com/alexfayers/cline-hooks/commit/f130dd0371fe9fa56d91612623202e2188861c29))
* **deps:** update all non-major dependencies ([#282](https://github.com/alexfayers/cline-hooks/issues/282)) ([34070d9](https://github.com/alexfayers/cline-hooks/commit/34070d9ee1d5f9f7c095b0f4f1e63d794f430c7c))
* **deps:** update all non-major dependencies ([#285](https://github.com/alexfayers/cline-hooks/issues/285)) ([c869ead](https://github.com/alexfayers/cline-hooks/commit/c869eadd341a7b6fe55724ef902543e146e2b4d9))

## [0.7.0](https://github.com/alexfayers/cline-hooks/compare/v0.6.0...v0.7.0) (2026-11-28)


### Features

* add a --version flag to cline-hook ([#276](https://github.com/alexfayers/cline-hooks/issues/276)) ([4f9b96a](https://github.com/alexfayers/cline-hooks/commit/4f9b96af3a17e7a34541ae1e4a4cc73a84132a40))
* add a plugins verb that disables or enables a plugin for every session ([#266](https://github.com/alexfayers/cline-hooks/issues/266)) ([ae88079](https://github.com/alexfayers/cline-hooks/commit/ae880795fbe1f553613cad52c313dce54102d370))
* add cline-hook serve ([#278](https://github.com/alexfayers/cline-hooks/issues/278)) ([464c461](https://github.com/alexfayers/cline-hooks/commit/464c4616198ffe63f24a61f3cb652ea537f500d3))
* block gh posts whose body holds a truncation marker ([#275](https://github.com/alexfayers/cline-hooks/issues/275)) ([ab1b5da](https://github.com/alexfayers/cline-hooks/commit/ab1b5da4a2f444c6c3037d96e4474366b457f354))
* exit non-zero from cline-hook plugins when a plugin fails to load ([#277](https://github.com/alexfayers/cline-hooks/issues/277)) ([9f88c49](https://github.com/alexfayers/cline-hooks/commit/9f88c49cebfe1b4e5254d7fd4a36c31a725ffa9e))


### Miscellaneous Chores

* **deps:** update all non-major dependencies ([#264](https://github.com/alexfayers/cline-hooks/issues/264)) ([6b3e54d](https://github.com/alexfayers/cline-hooks/commit/6b3e54d9320755714cc694b3ee54cd3b33534442))
* **deps:** update all non-major dependencies ([#267](https://github.com/alexfayers/cline-hooks/issues/267)) ([c37142a](https://github.com/alexfayers/cline-hooks/commit/c37142ac77913c5fd4fbf5e0e74582b8a66e74a6))

## [0.6.0](https://github.com/alexfayers/cline-hooks/compare/v0.5.0...v0.6.0) (2026-11-27)


### Features

* add an uninstall verb for every frontend that removes only cline-hooks' own entries ([#260](https://github.com/alexfayers/cline-hooks/issues/260)) ([afb0f62](https://github.com/alexfayers/cline-hooks/commit/afb0f620e3b4f6749fedf6088c33d041087b2d98))
* only enforce memory reminders once a memory server responds ([#263](https://github.com/alexfayers/cline-hooks/issues/263)) ([db05fab](https://github.com/alexfayers/cline-hooks/commit/db05fab8042918f8b390cb8315e403d8f5c238af))


### Bug Fixes

* delete context-anchor files not written for 7 days ([#262](https://github.com/alexfayers/cline-hooks/issues/262)) ([b0f6997](https://github.com/alexfayers/cline-hooks/commit/b0f6997129f60704eedf9dca8f5d492995759f8c))

## [0.5.0](https://github.com/alexfayers/cline-hooks/compare/v0.4.0...v0.5.0) (2026-11-26)


### Features

* drop pi hook state once a rewind, /tree or compaction removes its point from the context ([#256](https://github.com/alexfayers/cline-hooks/issues/256)) ([0d99c02](https://github.com/alexfayers/cline-hooks/commit/0d99c0228129f832953de791065432f4b5eeb1f7))
* keep state under the shared llm-prompts root, copied once from the old folder ([#254](https://github.com/alexfayers/cline-hooks/issues/254)) ([910a39a](https://github.com/alexfayers/cline-hooks/commit/910a39a3277c1c73b6d4cf31ed7cfddac790e5a8))
* report ahead/behind counts against the cached upstream in session-start git context ([#258](https://github.com/alexfayers/cline-hooks/issues/258)) ([92447ab](https://github.com/alexfayers/cline-hooks/commit/92447abdeeb39bd3335361cc0e95466413f04771))


### Bug Fixes

* cap hook memory by data segment instead of address space ([#259](https://github.com/alexfayers/cline-hooks/issues/259)) ([52cffc2](https://github.com/alexfayers/cline-hooks/commit/52cffc26740de14ef90e868e450481b63b976f4f))

## [0.4.0](https://github.com/alexfayers/cline-hooks/compare/v0.3.2...v0.4.0) (2026-11-26)


### Features

* block inline python and node scripts that parse JSON from stdin ([#253](https://github.com/alexfayers/cline-hooks/issues/253)) ([8da0348](https://github.com/alexfayers/cline-hooks/commit/8da03486e29726aa2f85c86259f48bcf20ac55ab))
* give an oversized recursive search the workspace as its path ([#246](https://github.com/alexfayers/cline-hooks/issues/246)) ([74264d2](https://github.com/alexfayers/cline-hooks/commit/74264d229930fe78af4de55d38d076b8dfafc815))
* give pi bash calls a default timeout ([#242](https://github.com/alexfayers/cline-hooks/issues/242)) ([82a28d6](https://github.com/alexfayers/cline-hooks/commit/82a28d62f00cb8e7f50f67cb31e7cf74efbee631))
* move a fork's foreground watch to the background ([#251](https://github.com/alexfayers/cline-hooks/issues/251)) ([1f5d370](https://github.com/alexfayers/cline-hooks/commit/1f5d370824bcad3897fa1f56a2a8137586de8cd0))
* redirect a filtered build's output to a log instead of blocking ([#247](https://github.com/alexfayers/cline-hooks/issues/247)) ([2897a0f](https://github.com/alexfayers/cline-hooks/commit/2897a0fe596586fcdf86a389b408dafbbe9a50e8))
* redirect a writer's edit in the primary checkout to its worktree ([#248](https://github.com/alexfayers/cline-hooks/issues/248)) ([5abcb4b](https://github.com/alexfayers/cline-hooks/commit/5abcb4bc7fc2a75b92a0e454c1e63a42bc07d6d6))
* run a call and add its skill text once instead of blocking ([#245](https://github.com/alexfayers/cline-hooks/issues/245)) ([92577f9](https://github.com/alexfayers/cline-hooks/commit/92577f90fa5a92153a7750b172b8f3928cb4681b))
* send the lead's test runs, debugging and large reads to a fork ([#252](https://github.com/alexfayers/cline-hooks/issues/252)) ([6efee69](https://github.com/alexfayers/cline-hooks/commit/6efee69e54624617501709f0287e3f19bceedc02))


### Bug Fixes

* let the delegation note allow a small fix inline ([#244](https://github.com/alexfayers/cline-hooks/issues/244)) ([952457b](https://github.com/alexfayers/cline-hooks/commit/952457b9476facbaaa1aaf03cc7b406f815a51ca))
* show a skill note once whether or not it has the reminder prefix ([#250](https://github.com/alexfayers/cline-hooks/issues/250)) ([9e82283](https://github.com/alexfayers/cline-hooks/commit/9e822837ce7329e0a0b9aeb9e1185e633381a7ca))


### Miscellaneous Chores

* sync shared files from llm-prompts-ci ([#230](https://github.com/alexfayers/cline-hooks/issues/230)) ([faa534d](https://github.com/alexfayers/cline-hooks/commit/faa534d7762ee5f84d2a3befe17d7d34d3793d4b))

## [0.3.2](https://github.com/alexfayers/cline-hooks/compare/v0.3.1...v0.3.2) (2026-11-25)


### Bug Fixes

* run hooks without a memory cap where macOS rejects it ([#226](https://github.com/alexfayers/cline-hooks/issues/226)) ([a083816](https://github.com/alexfayers/cline-hooks/commit/a08381688214fd6dad0e5d68b6d369477f2e0b53))


### Miscellaneous Chores

* **deps:** update all non-major dependencies ([#227](https://github.com/alexfayers/cline-hooks/issues/227)) ([419f743](https://github.com/alexfayers/cline-hooks/commit/419f7437153812f20a06029273dcf5703cc65e2f))

## [0.3.1](https://github.com/alexfayers/cline-hooks/compare/v0.3.0...v0.3.1) (2026-11-25)


### Bug Fixes

* cap hook memory, CPU time and run time ([#203](https://github.com/alexfayers/cline-hooks/issues/203)) ([43d19e8](https://github.com/alexfayers/cline-hooks/commit/43d19e8dbd8a1ddcc6d1c3c6b69fbe68d0caef3d))


### Performance Improvements

* **pi:** stream the transcript when finding the active branch ([#204](https://github.com/alexfayers/cline-hooks/issues/204)) ([a0daf35](https://github.com/alexfayers/cline-hooks/commit/a0daf35e382a884bab15753dc46554912b29a732))

## [0.3.0](https://github.com/alexfayers/cline-hooks/compare/v0.2.3...v0.3.0) (2026-11-24)


### Features

* add opencode 2.x frontend and bridge plugin ([#194](https://github.com/alexfayers/cline-hooks/issues/194)) ([2fcce78](https://github.com/alexfayers/cline-hooks/commit/2fcce78ecbebd8c8408353b87157448fb389aaec))


### Miscellaneous Chores

* **deps:** refresh fayers-configs source ([#223](https://github.com/alexfayers/cline-hooks/issues/223)) ([a86e916](https://github.com/alexfayers/cline-hooks/commit/a86e9168c6f4fac9325a948f6909c7d5f6219625))
* **deps:** update all non-major dependencies ([#219](https://github.com/alexfayers/cline-hooks/issues/219)) ([7d4c5d9](https://github.com/alexfayers/cline-hooks/commit/7d4c5d9177b888a409c9275f3c650e1cfa46307f))
* **deps:** update github actions ([#221](https://github.com/alexfayers/cline-hooks/issues/221)) ([09ad74e](https://github.com/alexfayers/cline-hooks/commit/09ad74ee1b22c2891d03a58d2f535f240e23e0eb))
* match the Biome schema to the locked version ([#222](https://github.com/alexfayers/cline-hooks/issues/222)) ([ce33e59](https://github.com/alexfayers/cline-hooks/commit/ce33e5963d9a27fe6dac69ae256d3dc0dca07eb4))

## [0.2.3](https://github.com/alexfayers/cline-hooks/compare/v0.2.2...v0.2.3) (2026-11-23)


### Miscellaneous Chores

* **deps:** lock file maintenance ([#214](https://github.com/alexfayers/cline-hooks/issues/214)) ([86341e9](https://github.com/alexfayers/cline-hooks/commit/86341e9dd3654336f06ecd9ddda0b5d5a55b72aa))

## [0.2.2](https://github.com/alexfayers/cline-hooks/compare/v0.2.1...v0.2.2) (2026-11-22)


### Miscellaneous Chores

* **deps:** update github actions ([#212](https://github.com/alexfayers/cline-hooks/issues/212)) ([3d28b99](https://github.com/alexfayers/cline-hooks/commit/3d28b9990f9fb9d45b9d849edf1cabd278c85ce5))

## [0.2.1](https://github.com/alexfayers/cline-hooks/compare/v0.2.0...v0.2.1) (2026-11-21)


### Performance Improvements

* **hooks:** read git context with plain git commands ([#205](https://github.com/alexfayers/cline-hooks/issues/205)) ([69a7893](https://github.com/alexfayers/cline-hooks/commit/69a7893f635137f07c7e19a4e1836e0534f69120))


### Miscellaneous Chores

* sync shared files from llm-prompts-ci ([#210](https://github.com/alexfayers/cline-hooks/issues/210)) ([625d44b](https://github.com/alexfayers/cline-hooks/commit/625d44bea71b0a609c43a17b8636ac959b21faa5))

## [0.2.0](https://github.com/alexfayers/cline-hooks/compare/v0.1.4...v0.2.0) (2026-11-20)


### Features

* ask subagents to request a replacement at 200k tokens ([#200](https://github.com/alexfayers/cline-hooks/issues/200)) ([8ce86ee](https://github.com/alexfayers/cline-hooks/commit/8ce86ee3012933f6431fe1cb36d169cb47027a80))

## [0.1.4](https://github.com/alexfayers/cline-hooks/compare/v0.1.3...v0.1.4) (2026-11-19)


### Bug Fixes

* set up logging only when the cline-hook command runs ([#198](https://github.com/alexfayers/cline-hooks/issues/198)) ([91497f7](https://github.com/alexfayers/cline-hooks/commit/91497f7f19242d293d1b3b4dbd40abd38759e29d))


### Miscellaneous Chores

* **deps:** update all non-major dependencies ([#199](https://github.com/alexfayers/cline-hooks/issues/199)) ([da04981](https://github.com/alexfayers/cline-hooks/commit/da049818cda9bce3e08ddeb748db8cebf32e081a))
* sync shared files from llm-prompts-ci ([#196](https://github.com/alexfayers/cline-hooks/issues/196)) ([6db2846](https://github.com/alexfayers/cline-hooks/commit/6db28468f4790500a5170e84eac977a2de5ebf65))

## [0.1.3](https://github.com/alexfayers/cline-hooks/compare/v0.1.2...v0.1.3) (2026-11-18)


### Bug Fixes

* **pi:** give forks their own identity so they keep the lead's skill reads ([#191](https://github.com/alexfayers/cline-hooks/issues/191)) ([8293e90](https://github.com/alexfayers/cline-hooks/commit/8293e90bdd8dc89c6951d078740c13f8b3d60e90))

## [0.1.2](https://github.com/alexfayers/cline-hooks/compare/v0.1.1...v0.1.2) (2026-11-17)


### Bug Fixes

* **pi:** send a pi-context writer's worktree as the hook cwd ([#187](https://github.com/alexfayers/cline-hooks/issues/187)) ([6b8c722](https://github.com/alexfayers/cline-hooks/commit/6b8c72271150d3703c3b0b05ed60cf2b5dac6915))


### Miscellaneous Chores

* **deps:** update all non-major dependencies ([#189](https://github.com/alexfayers/cline-hooks/issues/189)) ([fb77354](https://github.com/alexfayers/cline-hooks/commit/fb77354890b00d43dd3866a73de8d9b0adbd1632))
* sync shared files from llm-prompts-ci ([#188](https://github.com/alexfayers/cline-hooks/issues/188)) ([8c0d600](https://github.com/alexfayers/cline-hooks/commit/8c0d600b9369bf80b29ca292b230f67a041be8e1))

## [0.1.1](https://github.com/alexfayers/cline-hooks/compare/v0.1.0...v0.1.1) (2026-11-16)


### Miscellaneous Chores

* **deps:** lock file maintenance ([#185](https://github.com/alexfayers/cline-hooks/issues/185)) ([4b0edab](https://github.com/alexfayers/cline-hooks/commit/4b0edab341a66f91d38a4b12fbab784f62d432ef))
* **deps:** update all non-major dependencies ([#180](https://github.com/alexfayers/cline-hooks/issues/180)) ([d71fb45](https://github.com/alexfayers/cline-hooks/commit/d71fb459a31f48b4c731a790cf5225f3a9f90bb3))
* sync Copilot review rules from llm-prompts-ci ([#181](https://github.com/alexfayers/cline-hooks/issues/181)) ([250d69a](https://github.com/alexfayers/cline-hooks/commit/250d69a93125e857392e89774d4c548fb14055d6))
* sync shared files from llm-prompts-ci ([#182](https://github.com/alexfayers/cline-hooks/issues/182)) ([ad3488e](https://github.com/alexfayers/cline-hooks/commit/ad3488edb54e8e3fa5643c2d83dbd3baa4f2d665))
* sync shared files from llm-prompts-ci ([#184](https://github.com/alexfayers/cline-hooks/issues/184)) ([30d554f](https://github.com/alexfayers/cline-hooks/commit/30d554f44e0798074c31c7403697dfb8a1cc4194))
