# Diagnóstico de problemas

Comece com `bench --site <site> provisioning plan`. Preserve o identificador completo da origem (`app:path#index`) ao relatar um erro. Remova valores sensíveis dos relatórios antes de compartilhá-los.

<div class="admonition tip" markdown>
<p class="admonition-title">Encontre pelo sintoma</p>

- [Comando indisponível ou nenhum manifest encontrado](#comando-indisponivel-ou-nenhum-manifest-encontrado)
- [Declarações ou dependências inválidas](#declaracoes-ou-dependencias-invalidas)
- [Permissão negada](#permissao-negada)
- [Código de saída 1](#codigo-de-saida-1)
- [Aplicação falha após alterar schema](#aplicacao-falha-apos-alterar-schema)
- [Fontes externas](#fontes-externas)

</div>

## Comando indisponível ou nenhum manifest encontrado

| Sintoma                             | Verificação                                                                                                                                                         |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Comando `provisioning` indisponível | O CLI exige Provisioning registrado no Bench. A biblioteca instalada somente por wheel oferece a API Python, sem registrar comandos Bench.                          |
| Plano inesperadamente vazio         | O consumidor está instalado no site, os hooks declaram caminhos corretos e os arquivos JSON estão diretamente no diretório declarado. A descoberta não é recursiva. |
| Hooks alterados não reconhecidos    | Execute `bench --site <site> clear-cache` e repita. Confira os consumidores selecionados em `from_apps`.                                                            |
| Caminho inválido ou fora da raiz    | Caminhos são relativos ao pacote Python do consumidor. Caminhos absolutos, symlinks e travessia que escapam da raiz são rejeitados.                                 |

Consulte [instalação](index.md#instalacao) e [descoberta de manifests](manifest-format.md#declaracao-de-manifests).

## Declarações ou dependências inválidas

- Tipo de recurso desconhecido: confira a escrita e o registro dos handlers do consumidor.
- Recurso duplicado: cada chave de handler e alvo físico deve ser declarado uma vez nos manifests selecionados. IDs não tornam alvos duplicados distintos.
- Dependência ausente: confira o ID com escopo por app e selecione seu consumidor explicitamente. Ciclos e pré-requisitos ausentes falham antes das leituras dos handlers.
- Campo ausente no planejamento: um Custom Field novo deve ser ancestral de dependência explícita. A ordem no arquivo não basta.
- Property Setter inválido: propriedade e alvo devem existir, mesmo com `property_type` explícito.
- DocType-alvo ausente: deve existir durante a leitura dos recursos de schema. Uma dependência não introduz um DocType futuro nesta execução.

Consulte [dependências e schema planejado](manifest-format.md#dependencias-de-schema).

## Permissão negada

Admitir um DocType não concede acesso. Confira permissões nativas de DocType, documento e campos do usuário executor. Leituras de schema também exigem acesso a Custom Field ou Property Setter, inclusive campos consultados internamente. Um registro inacessível causa erro, sem aparentar ausência. Não ignore permissões para fazer um plano passar.

## Código de saída 1

| Operação                             | Significado                                                                                                                                                 |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `plan`                               | Violação ou erro impede a validação. Criações/atualizações managed, por si só, não geram saída 1.                                                           |
| `apply`, violação inicial            | Nenhum lote começa. Corrija a declaração ou o estado do site antes de repetir.                                                                              |
| `apply`, violação final de validação | Um save alterou um recurso validate. O CLI solicita rollback da transação aberta.                                                                           |
| `apply`, instabilidade               | Valores managed divergem após salvar ou um recurso criado divergiu/desapareceu. O CLI confirma a transação aberta e retorna 1; isso não significa rollback. |
| `apply`, erro nativo                 | Leia a exceção Frappe original e o diagnóstico retido. O CLI solicita rollback da transação aberta.                                                         |

A biblioteca preserva exceções nativas e deixa as transações com o chamador. Inspecione `Provisioner.last_plan`, `Plan.execution`, `applied`, `unstable` e `final_violations`; o [diagnóstico de execução](api.md#diagnostico-de-execucao) explica seus significados.

## Aplicação falha após alterar schema

O <div class="admonition warning" markdown>

<p class="admonition-title">Não presuma reversão completa</p>

MariaDB pode confirmar metadados de Custom Field ou Property Setter e escritas anteriores antes de executar `ALTER TABLE`. Mesmo uma alteração que falha pode deixar esses registros persistidos. O rollback do CLI alcança somente a transação aberta.

</div>

1. Preserve a exceção e o relatório. `current_batch` pode estar parcial; lotes `applied` concluídos não comprovam commits individuais.
1. Inspecione registros, metadados nativos e schema físico em reprodução descartável ou por administração autorizada.
1. Corrija a causa e execute plan novamente antes de decidir repetir apply. Provisioning não compensa automaticamente nem promete que rollback restaurou o site.

Criações ou atualizações restantes no plano podem ser divergências esperadas. Instabilidade inesperada pode vir de arredondamento, padrões, validações ou hooks dos controllers; compare a declaração com os valores persistidos. A verificação não isola o site de mudanças concorrentes.

## Relate um problema reproduzível

<details class="note" markdown>
<summary>O que incluir no relato</summary>

Inclua versões do pacote e Frappe, modo de adoção, manifest mínimo e dependências, comando/código de saída, exceção e relatório. Reproduza problemas de schema somente em site descartável. [Relatos sensíveis de segurança](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/security/policy) seguem a política do repositório.

</details>

## Falhas de ownership e adoção

Managed existente exige adoção explícita quando a persistência está habilitada. A adoção seleciona declarações por `app:ID`: quando o plano indicar `declare an id to adopt it`, adicione primeiro um `id` à declaração. `adopt --pending` adota de uma vez todas as primeiras adoções. Não é permitido sobrescrever outro proprietário. Lotes interrompidos ou parciais permanecem pendentes; confira o site e a declaração antes de adotar explicitamente para o mesmo consumidor. Não exclua registros de estado para contornar conflitos. Schema de estado ausente exige migração normal do app instalado; backend indisponível nunca desativa as verificações silenciosamente.

## Recupere uma reserva abandonada

Se uma execução interrompida reservou um recurso ainda ausente, a adoção não pode criá-lo. Revise a falha e libere explicitamente somente a reserva pendente:

```bash
bench --site SITE provisioning recover --resource consumer_app:setting
bench --site SITE provisioning recover --resource consumer_app:setting --apply
```

A recuperação exige System Manager, permissões nativas de leitura/criação, lock na confirmação e transação sem escritas pendentes. Nunca libera ownership confirmado, reserva de outro consumidor nem registro existente. Na API, use `provisioner.recover("consumer_app:setting", dry_run=False)` dentro de `execution_lock()`; `get_schema("recovery")` descreve o JSON retornado. Nenhum dado de recurso é criado ou excluído.

## Histórico pendente ou interrompido

Resultado transacional `pending` significa que nenhum commit/rollback final foi observado; não significa ausência de persistência. Mantenha o lock até a decisão do consumidor. Após perda da conexão/processo, a próxima mutação rastreada registra resultado desconhecido; consultas continuam somente leitura. Revise ownership pendente separadamente: adote o alvo existente ou recupere explicitamente o alvo ausente. Nunca deduza posse somente de um histórico bem-sucedido.

## Fontes externas

| Sintoma                                                                | Verificação                                                                                                                                                                                                               |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `must be absolute`, `is not a directory` ou `has no provisioning.json` | Cada item de `provisioning_sources` é `{"path": "<diretório absoluto>"}` e o diretório tem `provisioning.json` na raiz.                                                                                                   |
| `is an app name`                                                       | O nome da fonte é igual a um app instalado, a um app do Bench, `frappe` ou `frappe_provisioning`. Escolha um nome que nenhum app use.                                                                                     |
| `requires apps that are not installed`                                 | Instale o app, ou use `"when_missing": "skip"` no grupo quando o site legitimamente não o tem.                                                                                                                            |
| `contains no manifests` ou um plano sem os arquivos esperados          | Os caminhos dos grupos são relativos à raiz da fonte; arquivos terminam em `.json` e nenhuma parte do caminho pode começar com ponto. Rode `bench --site <site> provisioning sources` para ver a quantidade de manifests. |
| `groups ... overlap`                                                   | Um diretório foi listado junto com um de seus subdiretórios. Mantenha cada arquivo em exatamente um grupo.                                                                                                                |
| `untrusted_repository`                                                 | O Git recusa um checkout de outro usuário, comum em volumes montados. Faça o usuário do Bench ser dono do checkout, ou adicione-o com `git config --global --add safe.directory <caminho>` para esse usuário.             |
| `requires a clean Git checkout`                                        | Faça commit ou descarte as alterações abaixo da fonte, faça checkout de um commit, ou desative `require_clean_git` fora de produção.                                                                                      |
| `already declared` entre duas fontes                                   | Uma fonte base e uma de ambiente declaram o mesmo recurso. Mantenha-o em uma só fonte; sobrescritas não são suportadas.                                                                                                   |

Veja [fontes externas](external-sources.md).
