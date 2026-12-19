# Changelog

## [0.6.1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.6.0...v0.6.1) (2026-12-19)


### Documentation

* add Frappe Gems badge to README ([6c72de6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/6c72de6931208f7feb256d4731e3aa219dd3d3e0))
* **roadmap:** remove the priority column ([91584c6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/91584c6ca66a879045669698ce89d6350b8af136))
* use the official Frappe Gems badge ([9292429](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/9292429ce2303685586c9811dff5ec8abb280ae4))

## [0.6.0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.5.0...v0.6.0) (2026-12-16)


### Features

* **sources:** provision manifests from external directories ([1cceed4](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/1cceed4fd36cf70f9565f9be516efb8e93617adc))
* **sources:** provision manifests from external directories ([c079346](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/c0793467cfd6b3a96cff6c7668d9bd392ebadd09))


### Bug Fixes

* **sources:** require consumed configuration to be tracked ([2da9400](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/2da9400f31557e5d6d32878483a4db7371994dd4))
* **sources:** validate groups only for selected consumers ([0e5231b](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/0e5231b9d8a9de0a73fd878c0e6452b06a5fcbb4))


### Documentation

* **roadmap:** confirm reviewed features and remove unused public placeholder ([f5f7621](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/f5f7621867dc0037556ab2f5e9ddadb298124154))

## [0.5.0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.4.0...v0.5.0) (2026-12-16)


### Features

* **adoption:** add explicit permission-checked resource adoption ([464f226](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/464f226b77ec557884695c4e7c269d6d8d64cde2))
* **history:** expose durable execution outcomes through API and CLI ([3a4d4fb](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/3a4d4fb20a3c0bb744d97d3046d4255b7fcd236c))
* **history:** persist sanitized execution events and outcomes ([7f87adc](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/7f87adc33500f2f3c5f25f53fe06a0500971ace9))
* **history:** record durable provisioning execution outcomes ([e6f0190](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e6f0190e2de2371ebf971dc0d045e51eb570dd1d))
* **ownership:** add configurable state and explicit resource adoption ([fe03849](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/fe038496eed6be0535dbc3a97687ebf56ce16417))
* **ownership:** enforce consumer ownership during provisioning ([fbb3e07](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/fbb3e07c50b63b6d783c13fb00180b90e70392d6))
* **state:** add configurable storage and isolated Frappe backend ([67e45f4](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/67e45f49bd8ecb82a9b1d6a4fbf5ebd07da07b44))


### Bug Fixes

* **ci:** publish documentation after reused validation ([223115b](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/223115b70df75787023a3bab55b2b0ec1ea225a7))
* **history:** add retention and keep post-commit settlement failures ([cf907cc](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/cf907cc2607af78dd4fa7272bf812594acf9d646))
* **ownership:** ease first adoption, report post-commit settlement, cut state calls ([76d7f01](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/76d7f01be53a64cfd6a60dab7db1a2c90e91e9ea))
* **ownership:** keep failed executions unresolved before transaction settlement ([8a3f7fb](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/8a3f7fb33edc3b654602c9c7b6c93d184eec2f3c))
* **ownership:** recover abandoned reservations for absent resources ([51f4809](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/51f48090dc89f7972ca9c1518a48cc43cbb0d3f6))
* **ownership:** settle recreated and failed schema claims conservatively ([76e97f6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/76e97f637eb9c39c574a0226855c2a0af36a9cab))
* **state:** preserve active provisioning errors during settlement ([b44fab5](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/b44fab5298f7f28e2b9810c378110a427b312d4a))
* **state:** require execution lock through transaction settlement ([cd9d123](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/cd9d123f092c1efb2c2bbc1123c41bda416010e5))


### Documentation

* describe optional ownership in repository overview ([0af2f94](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/0af2f94e3d37655ee92ae09d23207c50d7e5c72d))
* **ownership:** clarify cooperative and transaction boundaries ([8e43ba1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/8e43ba1a12a5f71f7e4026e9d5a7a2d7472ef0db))

## [0.4.0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.3.1...v0.4.0) (2026-12-16)


### Features

* **automation:** add JSON reports, schemas and execution locking ([e3f7518](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e3f7518dc9f84298f863a1ef6f76563d1a132a16))
* **export:** add explicit selection and handler export contract ([61a4417](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/61a4417e253d79ac72b17fb3ee22f44ff2954f55))
* **export:** support explicit native configuration export ([74a822e](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/74a822ebb302b1937c199b236a5bd32f812af03c))
* **handlers:** export native resources with permission checks ([f40992f](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/f40992f0bd5f47f9ad1a74fe1cc00e28d03a57e2))
* **locking:** coordinate apply through explicit execution locks ([74894eb](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/74894eb6cf8ea101fc28fc33dec980b757626dfb))
* **report:** add versioned JSON results for plan and apply ([341f913](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/341f913dd86776c1074fda9616be04b2ab74edb4))
* **schema:** publish versioned provisioning schemas ([abd7490](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/abd7490d760881305083aea7603397d7b45f14cc))


### Bug Fixes

* **automation:** report JSON errors on stderr and harden lock cleanup ([a1284cc](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/a1284cc3f8b2effa6d2ede2f5dca0924c476e813))
* **ci:** reject unsuccessful native JUnit reports ([860d05c](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/860d05c0eeb82d767a65f87e5a0d7ef078a0fddd))
* **report:** redact schema defaults with uncertain credential types ([a289bba](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/a289bba9257ec459216f91247ce11169497c5f37))
* **schema:** accept compatible partial custom field manifests ([7dcc5c6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/7dcc5c6fe8174a7d813617dc31938c6caa2a4b05))


### Documentation

* **automation:** hold execution lock in embedded pipeline examples ([32057d4](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/32057d4ff0336a32cea9c98450f8c7c42653ed53))
* **contributing:** define branch names and prohibit AI prefixes ([0cd6001](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/0cd60016cfcf6263b6dd7140a7642cede751d2f7))

## [0.3.1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.3.0...v0.3.1) (2026-12-15)


### Bug Fixes

* **ci:** verify terminal job evidence when status lags ([bc27022](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/bc270226b273e43bb0a4f5c4d69ab1217cca26ba))
* **docs:** validate titled examples and nested Markdown ([070fa03](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/070fa030a74ba9a5d6b53d6fbd22c281b5d00e0f))
* **release:** publish merged releases through one verified workflow ([dff986d](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/dff986d5e1c99e85899017b42f6d8575f042dc16))


### Documentation

* add practical adoption and CI/CD guides ([ee4a2a3](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/ee4a2a3daa9e0e7e6894e90902404d4cae6b6d85))
* brand the landing pages and clarify navigation hierarchy ([d61c0c5](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/d61c0c5ebff9c4f80492271676e3aae87e341272))
* improve guide layouts and simplify diagrams ([e416c39](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e416c393e7231abedaf44fd2a3c67a77c672f86d))
* **readme:** add branded demo and maintainer credits ([9cd1dac](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/9cd1dac93b2ef690d62129dc81f48f148e410155))
* **readme:** link published documentation and simplify credits ([158355f](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/158355f953af0cec6d5ebdcd521c5be9efa52602))
* **roadmap:** add concise export and resource lifecycle goals ([e0aeece](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e0aeece1b0a42778e630ef0a39ae384cb03ec0c1))
* **roadmap:** confirm validated capabilities and remove repository operations ([e3eeb14](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e3eeb142192890fef7b5d9c0ffa86f47f849b110))
* simplify automation and clarify adoption paths ([d578448](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/d578448220ee8a10d4b4ca2e742f81753c53daeb))

## [0.3.0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.2.0...v0.3.0) (2026-12-15)


### Features

* **engine:** plan dependent documents against projected schema ([d016208](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/d016208a513b7f381542252ac5fb131d47497e6a))
* **engine:** plan dependent documents against projected schema ([7f1b44d](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/7f1b44d251ca783917f81ca80fd78389ab15d4d6))


### Bug Fixes

* **engine:** coerce projected custom field flags through native storage ([89a0e72](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/89a0e726e8e4b828381b84ee96f9caf86c10d917))
* **engine:** report reread writes and harden schema planning ([6c21a87](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/6c21a87d26b1a0b96afcebd35baddb00c73aafff))
* **engine:** retain partial execution state and clarify rollback limits ([25657d3](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/25657d357c8cd798f6418f354a03701ce0af35fb))
* **engine:** verify managed and validation resources after apply ([9c22405](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/9c22405bef6032fb7cb6b67c5a53e0ce87c84f7d))
* **handlers:** alter tables for Property Setter storage changes ([531604f](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/531604f9b3267029fd045237ad71af2585b47000))
* **handlers:** enforce native permissions when reading schema resources ([35131c8](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/35131c80da76bb35faa3bf91d4d98acae3b0d31e))
* **handlers:** validate property setter properties and planned targets ([f1ea2b5](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/f1ea2b597317921a0f5fb9e8b08236d2bd3e0f8b))
* harden provisioning reads and execution diagnostics ([89661d6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/89661d68b9f79be9ef0521f874130829514998b6))


### Performance Improvements

* **engine:** share dependency ancestry without transitive copies ([8cf6d26](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/8cf6d26cb82225de9c00c3de1bf78f252a5207a5))


### Documentation

* **roadmap:** define provisioning safety acceptance criteria ([ec92095](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/ec9209582a123de846daa721b49a100b23ba70fb))

## [0.2.0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.1.0...v0.2.0) (2026-12-14)


### Features

* **api:** support embedded provisioning through consumer hooks ([9a189f1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/9a189f1d76e98c3bd90daec125b5403bb7539f62))


### Bug Fixes

* **automation:** preserve publication gates with selective checks ([0c31eb8](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/0c31eb8cc910566bf75e9e1566c18991e22fc5f2))
* **ci:** handle missing bases and lint documentation Python ([4ed4a8f](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/4ed4a8f10d598d31cdc289a985801e5155b97f5d))
* **ci:** retain job provenance across partial reruns ([ca6c941](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/ca6c941de076f08babac59b1ede5c857189a3798))
* **ci:** strip credentials from cross-origin redirects ([60fe3cd](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/60fe3cd2f2e7ebdeec0e788112063eab75a2fb99))
* **ci:** verify checkout provenance and documentation inputs ([de0f0f8](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/de0f0f89058d5d62bcc19bd007fd02273c852190))
* **pages:** honor current deployment status and read permissions ([5080360](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/5080360f250819d6142d079b496d3b7397cd77e1))
* **pages:** publish after documentation approval without waiting for server tests ([c316ec9](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/c316ec977b924d9d273e9e5398abdeefce432863))


### Performance Improvements

* **ci:** locate evidence by fingerprint within a bounded lookup ([cf0f7ea](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/cf0f7eab50bbc01cdeb4d1d933b2c0e5ab3ce796))


### Documentation

* present library and app adoption paths ([c420b0d](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/c420b0da7d223939068fa7c420ca1f0bc7aede0f))
* **roadmap:** define embedded usage and selective validation ([8012410](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/80124109bb6b690b17183c5b95fe17128fa32a90))

## [0.1.0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.0.1...v0.1.0) (2026-12-14)

### Features

- **commands:** add bench provisioning plan and apply ([93775e1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/93775e1d2c64070a7035833fe1737d6a4731c245))
- **engine:** add declarative IDs and explicit dependencies ([65f57f1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/65f57f1c136e3196bf19a12afa8f07b2ff152e50))
- **engine:** add handler-defined structured comparison ([627f262](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/627f262f78de29cfd56e7f815322cf174216c4e6))
- **engine:** plan and apply manifests through registered handlers ([e99c159](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e99c1590befbdfe21576d09a2fc91dbdd7390172))
- **handlers:** add custom field handler ([3d94dd5](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/3d94dd5a47dbde1c1d6d5814c2acd19e3c5843bd))
- **handlers:** add property setter handler ([998e069](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/998e069af1accace8dd633171a77730173ea692c))
- **handlers:** configure Singles with shared document reconciliation ([e6f23e1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e6f23e113e225b1652995f545a483c89dd7495e7))
- **handlers:** provision admitted documents through the Frappe ORM ([b059721](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/b05972137d87bcbf74bfe05fe2bf84392cb8f002))
- **handlers:** reconcile child tables with explicit row keys ([97812dc](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/97812dc3b709e8132b315e862f8fc274904a4fe6))
- initialize app skeleton and project documentation ([39639a5](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/39639a59906e56454155e3eec5db00ef8ed294d2))

### Bug Fixes

- **ci:** configure TLS for disposable database clients ([e0d3218](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e0d32184f795fd4a7f55ce195485ab16c9bafe6f))
- **ci:** write JUnit reports to absolute bench paths ([ce2ac8b](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/ce2ac8b0d9b8d0ef46d26701a5893c75657f9ac1))
- **cli:** close failed connections and verify transaction handling ([a16e62d](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/a16e62dd6fad0360b8adf2027d3192b3084adcb3))
- **docs:** separate Pages artifact preparation and deployment ([7b8176c](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/7b8176c50faa532c057bbf804209e9b06fac5f3d))
- **engine:** harden manifests, handlers and apply after review ([464e890](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/464e890867af39a780dbf2bf3d1ff03474e5cd65))
- **engine:** preserve exact decimal values through JSON and comparisons ([8e31839](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/8e31839689d416309fa06c155b476d42c477d70f))
- **engine:** reject declarations resolving to the same document ([0653f3f](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/0653f3f2cd7ae193819e875e39792dff2d344d37))
- **handlers:** avoid redundant full child-table reconciliation ([5dbcc91](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/5dbcc91aa03cf0b5cd4f79d1c215859718b1fd4f))
- **handlers:** normalize numeric strings loaded from Single storage ([edc1c5f](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/edc1c5f1da943774fd9b74b21fafbf7efd9364fb))
- **handlers:** preserve inferred property types for null and empty declarations ([fc72271](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/fc722710ffdf96f395d138f2d7bffd794f266bc3))
- **handlers:** read authorized decimal columns before driver float conversion ([f39d12b](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/f39d12b9baf57ba84e88bc5fb365f30302fdd3e5))
- **handlers:** use native field permission API across Frappe majors ([45ea0d0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/45ea0d0dd3d42197c822053c53a5332ab65e2e0c))
- **manifests:** reject files resolving outside their application ([b722f78](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/b722f78ff8149d00611378d8211a81641d23f149))
- **release:** publish tags and releases at the exact verified merge commit ([af04a49](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/af04a494e6e62e7c883e11cf3e7a32d015b74b65))

### Documentation

- add concepts and roadmap ([d32edb6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/d32edb6a25e459ab5f4d10708faf2adf260fdbd1))
- add manually maintained Brazilian Portuguese site ([2c05bdb](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/2c05bdb3849465dbc4bc1a3726ead79de56c03e9))
- add navigation groups and system light dark theme selector ([31922b6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/31922b6f663494ea3766e05c0818a48c422861d5))
- render diagrams as SVG with native Mermaid support ([bd45508](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/bd45508d9cacac1bab51e70ecabbb8eb7ec9d1bc))
- **roadmap:** define priorities dependencies and acceptance criteria ([b3a1b88](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/b3a1b88f25f9641e03e8b076e34ea3f7865bc013))
- track every feature with its status in the roadmap ([1f228cb](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/1f228cb022266edc33d48976bec949b5baf32781))
