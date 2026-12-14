# Arquitetura

## Fluxo

```
hooks of installed apps
  ├─ provisioning_handlers ──▶ registry ──▶ one handler per resource type
  └─ provisioning_manifests ─▶ manifest ──▶ resources (validated, keyed)
                                               │
                                     planner ◀─┘  handler.read + policy
                                        │
                                       plan ──▶ executor ──▶ handler.create / handler.update
```

## Módulos

| Módulo | Responsabilidade |
|---|---|
| `engine/resource.py` | `Resource`, `Source`, `ProvisioningError`. |
| `engine/handler.py` | Classe base `Handler`. |
| `engine/registry.py` | Instancia handlers a partir do hook `provisioning_handlers`. |
| `engine/manifest.py` | Localiza, interpreta e valida manifests. |
| `engine/policies.py` | Uma função por política: (existência, diferenças) → ação. |
| `engine/dependencies.py` | Valida IDs e dependências; ordena recursos topologicamente. |
| `engine/planner.py` | Constrói o plano sem gravar dados. |
| `engine/executor.py` | Executa criações e atualizações do plano. |
| `engine/report.py` | Relatório textual de um plano. |
| `engine/__init__.py` | API pública: `plan()` e `apply()`. |
| `commands.py` | `bench provisioning plan` e `bench provisioning apply`. |
| `handlers/` | Handlers incluídos, registrados pelo próprio hook `provisioning_handlers` da aplicação. |

## API Python

```python
from frappe_provisioning import engine

plan = engine.plan()  # compares manifests with the site
plan = engine.apply()  # plans and applies; the caller commits
```

## Regras

- **Ordem.** O grafo completo de dependências é validado antes das leituras dos handlers. Dependências têm precedência; entre recursos disponíveis, o desempate utiliza `order` do handler, tipo e posição da declaração. Consultar [dependências nos manifests](manifest-format.md#ids-de-recursos-e-dependencias).
- **Violações bloqueiam.** Um plano com qualquer violação não aplica alterações.
- **Transações.** O motor não executa commit. O chamador confirma ou desfaz a transação; `bench provisioning apply` confirma em caso de sucesso e executa rollback em caso de erro. Alterações de schema feitas por uma aplicação malsucedida permanecem, pois causam commit no MariaDB.
- **Verificação de estabilidade.** Após gravar, o executor compara novamente os recursos escritos na ordem validada, sem reconstruir um grafo parcial de dependências. Um recurso que ainda difere é *instável*: o site alterou um valor declarado ao salvar. Por exemplo, o Frappe desativa `translatable` para campos numéricos. Recursos instáveis são apresentados no relatório e fazem `bench provisioning apply` encerrar com código 1; o manifest precisa ser corrigido.
- **Conexões.** A CLI encerra seu contexto mesmo quando a conexão falha; o rollback ocorre somente após uma conexão bem-sucedida.
- **Idempotência.** Aplicar um plano estável e planejar novamente resulta em um plano sem escritas.

## Handlers

Um handler herda de `frappe_provisioning.engine.handler.Handler`:

| Membro | Finalidade |
|---|---|
| `resource_type` | Nome utilizado nos manifests. |
| `order` | Posição do tipo de recurso na aplicação. |
| `identity_fields` | Atributos que identificam o recurso; não são comparados nem atualizados. Devem ser textos não vazios. |
| `optional_identity_fields` | Atributos de identidade que podem ser omitidos. |
| `validate(spec)` | Erros na spec. |
| `key(spec)` | Identidade do recurso. |
| `read(spec)` | Valores atuais dos atributos comparados ou `None` se o recurso não existir. |
| `create(spec)` | Cria o recurso. |
| `update(spec, changes)` | Grava os atributos diferentes. |
| `apply_changes(changes)` | Grava um lote contíguo do tipo. Dependências podem dividir o tipo em várias chamadas. A implementação base chama `create` e `update`. |

Os handlers são registrados em `hooks.py`:

```python
provisioning_handlers = {"my_type": "my_app.provisioning.MyTypeHandler"}
```

Um tipo registrado por duas aplicações ou um caminho que não pode ser importado causa erro.

`frappe_provisioning.engine.handler.non_scalar_errors(spec)` identifica atributos que não são texto, número, booleano ou null.
