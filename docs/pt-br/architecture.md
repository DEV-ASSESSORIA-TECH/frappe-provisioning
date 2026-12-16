# Arquitetura

## Fluxo

### Preparação e planejamento

```mermaid
%%{init: {"flowchart": {"curve": "basis", "rankSpacing": 20, "nodeSpacing": 24, "padding": 10, "wrappingWidth": 96, "minNodeWidth": 64}, "themeVariables": {"fontFamily": "Inter, Arial, sans-serif", "fontSize": "16px"}}}%%
flowchart LR
    accTitle: Entradas e planejamento
    accDescr: Hooks ou fontes explícitas fornecem manifests e handlers; recursos validados alimentam o planejador.
    inputs("Entradas"):::input --> resources("Validação"):::process --> plan("Plano"):::output
    classDef input stroke:#3b82f6,stroke-width:1.5px
    classDef process stroke-width:1.25px
    classDef output stroke:#10b981,stroke-width:1.5px
```

A descoberta transforma hooks e as fontes externas do site em fontes e registros explícitos. O registro escolhe um handler por tipo; o leitor carrega manifests, valida recursos e resolve suas chaves. O planejador combina `read`, `compare` e a política, sem escrever.

### Aplicação e verificação

```mermaid
%%{init: {"flowchart": {"curve": "basis", "rankSpacing": 20, "nodeSpacing": 24, "padding": 10, "wrappingWidth": 96, "minNodeWidth": 64}, "themeVariables": {"fontFamily": "Inter, Arial, sans-serif", "fontSize": "16px"}}}%%
flowchart LR
    accTitle: Execução do plano recalculado
    accDescr: O executor grava lotes na ordem de dependências e verifica as políticas finais.
    plan("Plano"):::input --> writes("Escritas"):::process --> verify("Releitura"):::output
    classDef input stroke:#3b82f6,stroke-width:1.5px
    classDef process stroke-width:1.25px
    classDef output stroke:#10b981,stroke-width:1.5px
```

O executor chama `create` e `update` por lotes. A [verificação final](#verificacao-final-das-politicas) relê os recursos e registra violações e instabilidade.

## Módulos

| Módulo                        | Responsabilidade                                                                                          |
| ----------------------------- | --------------------------------------------------------------------------------------------------------- |
| `api.py`                      | `Provisioner`, `ManifestSource` e `default_handlers` públicos.                                            |
| `engine/discovery.py`         | Hooks dos apps instalados selecionados e fontes externas configuradas adaptados para entradas explícitas. |
| `engine/external.py`          | Descritores de fontes externas, grupos e apps exigidos.                                                   |
| `engine/provenance.py`        | Revisão Git local, somente leitura, do diretório de uma fonte.                                            |
| `engine/resource.py`          | `Resource`, `Source`, `ProvisioningError`.                                                                |
| `engine/comparison.py`        | Compatibilidade escalar e comparação estruturada de JSON opcional.                                        |
| `engine/handler.py`           | Classe base `Handler`.                                                                                    |
| `engine/registry.py`          | Instancia handlers a partir do hook `provisioning_handlers`.                                              |
| `engine/manifest.py`          | Localiza, interpreta e valida manifests.                                                                  |
| `engine/policies.py`          | Uma função por política: (existência, diferenças) → ação.                                                 |
| `engine/dependencies.py`      | Valida IDs e dependências; ordena recursos topologicamente.                                               |
| `engine/planner.py`           | Constrói o plano sem gravar dados.                                                                        |
| `engine/executor.py`          | Executa criações e atualizações do plano.                                                                 |
| `engine/report.py`            | Relatório textual de um plano.                                                                            |
| `engine/__init__.py`          | API pública: `plan()` e `apply()`.                                                                        |
| `commands.py`                 | Comandos `bench provisioning`: plan, apply, sources, adopt, recover, history e export.                    |
| `handlers/document_fields.py` | Validação, normalização e serialização compartilhadas de campos escalares.                                |
| `handlers/child_tables.py`    | Validação pura de identidade das linhas e reconciliação de tabelas.                                       |
| `handlers/`                   | Handlers incluídos, registrados pelo próprio hook `provisioning_handlers` da aplicação.                   |

## API Python

A [referência da API](api.md) descreve os dois modos e a configuração explícita.

```python title="consumer_app/provisioning.py"
from frappe_provisioning import engine

plan = engine.plan()  # compares manifests with the site
plan = engine.apply()  # plans and applies; the caller commits
```

## Regras

- **Ordem.** O grafo completo de dependências é validado antes das leituras dos handlers. Dependências têm precedência; entre recursos disponíveis, o desempate utiliza `order` do handler, tipo e posição da declaração. Consultar [dependências nos manifests](manifest-format.md#ids-de-recursos-e-dependencias).
- **Violações bloqueiam.** Um plano com qualquer violação não aplica alterações.
- **Transações.** O motor não chama commit nem rollback na conexão do consumidor. Backends habilitados controlam transações separadas de estado. Operações nativas de schema podem confirmar transações; consultar [diagnóstico de execução](api.md#diagnostico-de-execucao) para falhas parciais e limites do rollback no CLI.
- **Verificação de estabilidade.** Consultar [verificação final das políticas](#verificacao-final-das-politicas) para verificações após a aplicação e comportamento do CLI nas falhas.
- **Conexões.** A CLI encerra seu contexto mesmo quando a conexão falha; o rollback ocorre somente após uma conexão bem-sucedida.
- **Idempotência.** Aplicar um plano estável e planejar novamente resulta em um plano sem escritas.

## Handlers

Um handler herda de `frappe_provisioning.engine.handler.Handler`:

| Membro                                     | Finalidade                                                                                                                                                              |
| ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `resource_type`                            | Nome utilizado nos manifests.                                                                                                                                           |
| `order`                                    | Posição do tipo de recurso na aplicação.                                                                                                                                |
| `identity_fields`                          | Atributos que identificam o recurso; não são comparados nem atualizados. A validação base exige textos não vazios; handlers podem definir identidades estruturadas.     |
| `optional_identity_fields`                 | Atributos de identidade que podem ser omitidos.                                                                                                                         |
| `validate(spec)`                           | Erros na spec.                                                                                                                                                          |
| `key(spec)`                                | Identidade do recurso.                                                                                                                                                  |
| `changes_schema`                           | Indica se escritas desse tipo alteram metadados; os lotes posteriores são relidos depois delas. A base é `False`.                                                       |
| `for_plan(effects, cache=)`                | Leitor restrito aos efeitos de ancestrais explícitos. `cache` é compartilhado pelos leitores de um plano. A base retorna o mesmo handler.                               |
| `planning_effect(change)`                  | Descrição opcional de uma escrita de schema; a base retorna `None`.                                                                                                     |
| `check_write(change)`                      | Gera erro se uma criação ou atualização planejada não puder ser gravada. Apenas lê; executa no planejamento e novamente antes de cada lote. A base aceita toda escrita. |
| `read(spec)`                               | Valores atuais dos atributos comparados ou `None` se o recurso não existir.                                                                                             |
| `export(selector, fields=..., tables=...)` | Exporta uma spec selecionada e autorizada. Opcional; a base rejeita exportação sem afetar plan/apply.                                                                   |
| `resolved_identity(spec, current)`         | Identidade física opcional do alvo; alvos duplicados causam erro antes das escritas.                                                                                    |
| `compare(spec, current)`                   | Diferenças no formato campo → (atual, desejado); chamado para recursos existentes no planejamento e na verificação de estabilidade.                                     |
| `compare_missing(spec)`                    | Diferenças opcionais de criação; a base retorna um objeto vazio.                                                                                                        |
| `create(spec)`                             | Cria o recurso.                                                                                                                                                         |
| `update(spec, changes)`                    | Grava os atributos diferentes.                                                                                                                                          |
| `apply_changes(changes)`                   | Grava um lote contíguo do tipo. Dependências podem dividir o tipo em várias chamadas. A implementação base chama `create` e `update`.                                   |

Os handlers são registrados em `hooks.py`:

```python title="consumer_app/hooks.py"
provisioning_handlers = {"my_type": "my_app.provisioning.MyTypeHandler"}
```

Um tipo registrado por duas aplicações ou um caminho que não pode ser importado causa erro.

`frappe_provisioning.engine.handler.non_scalar_errors(spec)` identifica atributos que não são texto, número, booleano ou null.

## Comparação

A implementação base de `Handler.compare(spec, current)` compara `compared_fields(spec)` com normalização escalar: null e campo ausente equivalem a texto vazio, booleanos equivalem a 0/1 e números decimais integrais equivalem a inteiros antes da conversão para texto. Os handlers incluídos preservam essas regras.

Um handler pode sobrescrever `compare` e utilizar `structured_diff(spec, current, fields)` de `engine.comparison`:

- Somente campos de primeiro nível selecionados são comparados; campos não declarados são ignorados.
- Cada valor JSON selecionado é completo. A ordem das chaves dos objetos é irrelevante; o conjunto completo de chaves importa. Listas preservam ordem e tamanho. Não há mesclagem profunda implícita.
- Os números 1 e 1.0 são iguais. Textos, números e booleanos são distintos.
- Um campo atual ausente utiliza o sentinela `MISSING`, exibido como `<missing>`. Ausência, null e texto vazio são diferentes.
- As entradas devem conter valores JSON com chaves textuais e números finitos. Literais decimais JSON preservam a precisão Decimal; datas exigem normalização pelo handler.
- As diferenças preservam valores completos como `campo: (atual, desejado)`; o executor base envia os valores desejados para `update`. Caminhos aninhados não representam patches.

A validação de schema verifica tipos e chaves das linhas sem construir operações de tabela. A reconciliação completa ocorre no planejamento, na releitura durante a aplicação e na verificação posterior. A comparação não modifica entradas nem grava dados. O mesmo método do handler orienta o planejamento e a verificação posterior de estabilidade.

A descoberta de apps instalados adapta hooks para fontes explícitas de manifests e declarações de handlers. O carregador lê arquivos dentro de cada raiz permitida e compartilha validação, precisão decimal e detecção de duplicatas com o carregador legado. A construção do registro recebe declarações independentemente da descoberta Frappe.

A [API Python](api.md) aceita hooks de consumidores selecionados e fontes explícitas. Chamadas legadas do motor coordenam todos os consumidores pela mesma orquestração. A admissão de DocTypes pertence a cada instância nova de handler.

## Metadados de planejamento

`handlers/schema.py` contém descrições de efeitos e projeções de metadados por recurso. Handlers nativos descrevem escritas planejadas de Custom Field e Property Setter. O planejador consolida efeitos transitivos na ordem de execução e os fornece somente aos descendentes. Leitores de Document e Singleton usam cópias independentes com esse escopo; metadados Frappe em cache e handlers registrados permanecem inalterados. Um plano lê os Property Setters armazenados uma vez por DocType. Projeções pertencem somente ao leitor atual e incluem efeitos do seu DocType; efeitos de outros DocTypes não alocam projeções. A projeção reflete campos planejados somente em `get_field`; membros que listam campos lançam `AttributeError`. Leituras numéricas usam o schema armazenado, evitando consultas a colunas futuras.

Após a primeira escrita de um handler com `changes_schema`, o executor relê os lotes posteriores com metadados nativos. Um handler que altera schema declara `changes_schema` mesmo sem `planning_effect`. Execuções sem escritas de schema preservam o caminho de leitura habitual. Consultar [dependências de schema](manifest-format.md#dependencias-de-schema) para limites transacionais.

Atributos projetados de Custom Field usam a conversão nativa de armazenamento do DocField; flags numéricas declaradas como texto seguem as mesmas regras da aplicação. Valores de Property Setter preservam o tipo nativo da propriedade, explícito ou inferido.

## Verificação final das políticas

Após todos os lotes, o executor relê cada recurso `managed` e `validate`, inclusive os inicialmente inalterados, e recursos `default` escritos. Diferenças managed entram em `Plan.unstable`, assim como recursos criados por esta aplicação que diferem ou desapareceram, qualquer que seja a política. Recursos `default` que já existiam não são comparados. Violações finais de validate entram em `Plan.final_violations` e provocam `ProvisioningError`; `Plan.violations` inicial é preservado. O CLI solicita rollback em vez do commit final nessas falhas. Instabilidade comum preserva commit e código de saída 1. A verificação não oferece isolamento contra alterações concorrentes posteriores.

A ancestralidade usa nós compartilhados com arestas diretas aos pais, o efeito do recurso e uma violação opcional. Uma travessia iterativa materializa e consolida somente o contexto do recurso atual, na ordem de execução. Não são retidos mapas transitivos nem cache global de prefixos de projeções; o tempo de travessia ainda pode crescer com o número de ancestrais alcançáveis.

## Fronteira de ownership persistente

O observador opcional verifica ownership no planejamento e antes de cada lote, reservando todas as escritas iniciais antes da execução. O estado usa transação isolada do backend; escritas nos recursos permanecem na transação do consumidor. A conclusão do lote registra evidências da identidade física; callbacks finalizam reservas após commit ou rollback do consumidor. Lotes falhos não comprovam ownership de escritas possivelmente parciais. Identidades dos handlers e permissões nativas continuam obrigatórias.
