# Changelog

## [0.1.0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/compare/v0.0.1...v0.1.0) (2026-12-14)


### Features

* **commands:** add bench provisioning plan and apply ([93775e1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/93775e1d2c64070a7035833fe1737d6a4731c245))
* **engine:** add declarative IDs and explicit dependencies ([65f57f1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/65f57f1c136e3196bf19a12afa8f07b2ff152e50))
* **engine:** add handler-defined structured comparison ([627f262](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/627f262f78de29cfd56e7f815322cf174216c4e6))
* **engine:** plan and apply manifests through registered handlers ([e99c159](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e99c1590befbdfe21576d09a2fc91dbdd7390172))
* **handlers:** add custom field handler ([3d94dd5](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/3d94dd5a47dbde1c1d6d5814c2acd19e3c5843bd))
* **handlers:** add property setter handler ([998e069](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/998e069af1accace8dd633171a77730173ea692c))
* **handlers:** configure Singles with shared document reconciliation ([e6f23e1](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e6f23e113e225b1652995f545a483c89dd7495e7))
* **handlers:** provision admitted documents through the Frappe ORM ([b059721](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/b05972137d87bcbf74bfe05fe2bf84392cb8f002))
* **handlers:** reconcile child tables with explicit row keys ([97812dc](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/97812dc3b709e8132b315e862f8fc274904a4fe6))
* initialize app skeleton and project documentation ([39639a5](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/39639a59906e56454155e3eec5db00ef8ed294d2))


### Bug Fixes

* **ci:** configure TLS for disposable database clients ([e0d3218](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/e0d32184f795fd4a7f55ce195485ab16c9bafe6f))
* **ci:** write JUnit reports to absolute bench paths ([ce2ac8b](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/ce2ac8b0d9b8d0ef46d26701a5893c75657f9ac1))
* **cli:** close failed connections and verify transaction handling ([a16e62d](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/a16e62dd6fad0360b8adf2027d3192b3084adcb3))
* **docs:** separate Pages artifact preparation and deployment ([7b8176c](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/7b8176c50faa532c057bbf804209e9b06fac5f3d))
* **engine:** harden manifests, handlers and apply after review ([464e890](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/464e890867af39a780dbf2bf3d1ff03474e5cd65))
* **engine:** preserve exact decimal values through JSON and comparisons ([8e31839](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/8e31839689d416309fa06c155b476d42c477d70f))
* **engine:** reject declarations resolving to the same document ([0653f3f](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/0653f3f2cd7ae193819e875e39792dff2d344d37))
* **handlers:** avoid redundant full child-table reconciliation ([5dbcc91](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/5dbcc91aa03cf0b5cd4f79d1c215859718b1fd4f))
* **handlers:** normalize numeric strings loaded from Single storage ([edc1c5f](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/edc1c5f1da943774fd9b74b21fafbf7efd9364fb))
* **handlers:** preserve inferred property types for null and empty declarations ([fc72271](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/fc722710ffdf96f395d138f2d7bffd794f266bc3))
* **handlers:** read authorized decimal columns before driver float conversion ([f39d12b](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/f39d12b9baf57ba84e88bc5fb365f30302fdd3e5))
* **handlers:** use native field permission API across Frappe majors ([45ea0d0](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/45ea0d0dd3d42197c822053c53a5332ab65e2e0c))
* **manifests:** reject files resolving outside their application ([b722f78](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/b722f78ff8149d00611378d8211a81641d23f149))
* **release:** publish tags and releases at the exact verified merge commit ([af04a49](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/af04a494e6e62e7c883e11cf3e7a32d015b74b65))


### Documentation

* add concepts and roadmap ([d32edb6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/d32edb6a25e459ab5f4d10708faf2adf260fdbd1))
* add manually maintained Brazilian Portuguese site ([2c05bdb](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/2c05bdb3849465dbc4bc1a3726ead79de56c03e9))
* add navigation groups and system light dark theme selector ([31922b6](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/31922b6f663494ea3766e05c0818a48c422861d5))
* render diagrams as SVG with native Mermaid support ([bd45508](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/bd45508d9cacac1bab51e70ecabbb8eb7ec9d1bc))
* **roadmap:** define priorities dependencies and acceptance criteria ([b3a1b88](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/b3a1b88f25f9641e03e8b076e34ea3f7865bc013))
* track every feature with its status in the roadmap ([1f228cb](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/commit/1f228cb022266edc33d48976bec949b5baf32781))
