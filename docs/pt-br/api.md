# API Python

Frappe Provisioning é uma biblioteca com um app Frappe opcional para coordenação. Handlers nativos exigem site Frappe inicializado e conectado. O chamador controla conexão, permissões e transações.

## Hooks dos consumidores selecionados

```python title="consumer_app/provisioning.py"
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

A seleção lê apenas apps instalados selecionados, na ordem de instalação, e depois as [fontes externas](external-sources.md) selecionadas do `provisioning_sources` do site, na ordem da lista. Os nomes podem ser de apps ou de fontes; sem argumentos, seleciona todos os apps instalados e todas as fontes configuradas. Handlers nativos ficam disponíveis mesmo sem instalar o app Provisioning. Caminhos idênticos são consolidados; implementações conflitantes falham. Dependências fora da seleção falham antes das leituras dos handlers.

`plan()` não escreve. `apply()` recarrega manifests e calcula um plano novo; não gerencia a conexão do consumidor nem chama commit/rollback nela. Um backend de estado habilitado controla somente sua conexão e transações separadas. O retorno é `Plan`, incluindo violações e recursos instáveis. Violações bloqueiam a aplicação. Alterações de schema MariaDB mantêm limites nativos de commit implícito.

## Configuração explícita

```python title="consumer_app/provisioning.py"
from pathlib import Path
from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers

provisioner = Provisioner(
    manifests=[ManifestSource("consumer_app", Path(__file__).parent, ("manifests",))],
    handlers=default_handlers(admitted_doctypes=["ToDo"]),
)
```

`ManifestSource(app, root, paths, recursive=False)` identifica o namespace do consumidor, a raiz permitida e arquivos JSON ou diretórios relativos. Arquivos de diretório carregam por nome; com `recursive=True`, subdiretórios visíveis também carregam, ordenados pelo caminho relativo. Caminhos e links simbólicos não podem escapar da raiz; a leitura verifica novamente esse limite. A configuração explícita não descobre hooks.

`default_handlers()` retorna instâncias novas dos handlers de custom field, property setter, document e singleton. A admissão explícita começa vazia e não concede permissões nativas. Handlers próprios são fornecidos como instâncias indexadas pelo tipo de recurso.

Handlers de documentos aceitam `admitted_doctypes=` e oferecem `set_admitted_doctypes()` para configuração pelas fábricas. O construtor legado sem argumentos mantém admissão por hooks. Fábricas configuram instâncias novas, incluindo subclasses com construtores sem argumentos.

## Fontes externas

```python title="consumer_app/provisioning.py"
import frappe
from frappe_provisioning.api import Provisioner, default_handlers, load_external_source

source = load_external_source(
    "/srv/provisioning/production",
    installed_apps=frappe.get_installed_apps(),
    reserved_names=frappe.get_all_apps(with_internal_apps=True),
)
provisioner = Provisioner(
    manifests=[],
    handlers=default_handlers(admitted_doctypes=source.document_doctypes),
    sources=[source],
)
```

`load_external_source(path, installed_apps=..., reserved_names=())` lê e valida o descritor `provisioning.json` de um diretório absoluto e retorna uma `ExternalSource`. Todos os erros do descritor são relatados de uma vez. `installed_apps` decide quais grupos ficam ativos; apps instalados, `reserved_names`, `frappe` e `frappe_provisioning` não podem ser o nome da fonte.

`Provisioner(..., sources=[...])` lê cada fonte depois dos `manifests` explícitos, com o nome da fonte. A admissão continua explícita. Cada `plan()` lê a revisão Git de todas as fontes e aplica `require_clean_git`; `describe_sources()` devolve as mesmas descrições. Veja [fontes externas](external-sources.md) para o descritor e as convenções.

## Exportação explícita

`export_resources(selection, policy=..., handlers=...)` retorna um manifest em memória, sem gravar arquivos, dados ou transações. A política é obrigatória: `managed`, `default` ou `validate`. O registro explícito de handlers evita descoberta global.

A seleção contém `resources`. Cada entrada informa `type`, `selector` e `fields`; `id` e `depends_on` locais são opcionais. Dependências inválidas falham antes das leituras. A saída preserva a ordem da seleção; dependências explícitas governam sua aplicação.

```python
from frappe_provisioning.api import export_resources

selection = {"resources": [{
    "type": "document",
    "selector": {"doctype": "ToDo", "identity": {"name": "review-task"}},
    "fields": ["description"],
}]}
manifest = export_resources(selection, policy="managed", handlers=handlers)
```

Um handler pode implementar `export(selector, fields=..., tables=...)` e retornar a spec. A implementação padrão rejeita exportação sem afetar plan/apply. Campos e valores de credenciais são rejeitados; texto, código e JSON arbitrários exigem revisão humana antes de compartilhar ou versionar.

Omitir `handlers` utiliza instâncias novas dos quatro handlers nativos. A seleção admite seus DocTypes somente para leitura de exportação, sem depender de hooks e sem alterar a admissão de plan/apply.

| Tipo              | Seletor                                       | Campos mínimos                            |
| ----------------- | --------------------------------------------- | ----------------------------------------- |
| `custom_field`    | `dt`, `fieldname`                             | `fieldtype`                               |
| `property_setter` | `doc_type`, `property`, `field_name` opcional | `value`, `property_type`                  |
| `document`        | `doctype`, `identity` por nome ou campos      | `fields` explícito, inclusive lista vazia |
| `singleton`       | `doctype`                                     | `fields` explícito, inclusive lista vazia |

`tables` mapeia nomes de tabelas para `strategy`, `key` e `fields`. As chaves são incluídas nas linhas e sua unicidade é validada. Campos de controle, Password, campos somente leitura e credenciais conhecidas são rejeitados, inclusive chaves sensíveis em valores JSON. Uma seleção inválida falha inteira, sem manifest parcial.

A exportação não inclui automaticamente dependências ou registros ligados. IDs e dependências são locais ao arquivo; mantenha dependências explícitas de Custom Fields nas declarações que os utilizam. Nomes e identidades devem ser adequados ao site de destino. A política `default` preserva Singles existentes logicamente; use `managed` quando os valores devam convergir.

## Coordenação

Comandos Bench do app e `engine.plan()` / `engine.apply()` coordenam todos os consumidores instalados. Consumidores incorporados escolhem acionamento e escopo. Um conjunto de recursos deve ter um coordenador; instalar o app não executa provisionamento automaticamente. Chamadas explícitas sobrepostas permanecem responsabilidade do chamador.

## Diagnóstico de execução

`Provisioner.last_plan` é o plano da última tentativa de apply. Ele é reiniciado antes do planejamento, permanece `None` se o planejamento falhar e continua disponível quando a execução provoca uma exceção. Exceções preservam seus tipos nativos. Um apply concluído retorna esse mesmo plano; chamar apenas `plan()` não o substitui.

| Campo do plano     | Como interpretar                                                                                                   |
| ------------------ | ------------------------------------------------------------------------------------------------------------------ |
| `violations`       | Violações do planejamento inicial; a verificação final não substitui esse resultado.                               |
| `writes`           | Criações e atualizações propostas pelo plano.                                                                      |
| `unstable`         | Recursos com diferenças inesperadas após a aplicação.                                                              |
| `final_violations` | Falhas de `validate` encontradas depois das escritas.                                                              |
| `applied`          | `None` antes da execução; depois, lista inicialmente vazia, atualizada a cada lote concluído. Não comprova commit. |
| `execution`        | `None` antes da execução; depois, um `ExecutionState`, também exportado por `frappe_provisioning.api`.             |

### Estado de execução

| Campo              | Valores e significado                                                                                |
| ------------------ | ---------------------------------------------------------------------------------------------------- |
| `status`           | `running`, `completed` ou `failed`. `completed` indica término; ainda é preciso conferir `unstable`. |
| `stage`            | `preflight`, `apply` ou `verify`.                                                                    |
| `current_batch`    | Recursos da etapa ativa. Se o lote falha internamente, suas escritas individuais são desconhecidas.  |
| `schema_attempted` | Indicação conservadora de tentativa de escrita por handler que altera schema.                        |

Lotes concluídos permanecem em `applied` quando um lote posterior falha. O lote com falha fica identificado em `current_batch`, sem afirmar que todos ou nenhum de seus recursos foram escritos.

<div class="admonition warning" markdown>
<p class="admonition-title">Aplicado não significa confirmado</p>

O CLI informa lotes concluídos, a etapa da falha e o lote atual. Rollback alcança somente a transação aberta. Após tentativas de schema, metadados e escritas anteriores podem permanecer confirmados mesmo se DDL falhar. A biblioteca não adiciona commit, rollback nem compensação à transação dos recursos e preserva a ordem de dependências. Hooks nativos e handlers externos também podem executar commit; `schema_attempted` falso não garante atomicidade.

</div>

<div class="admonition tip" markdown>
<p class="admonition-title">Continue daqui</p>

Consulte [integração CI/CD](ci-cd-integration.md#consumidores-somente-incorporados) para um wrapper com transação explícita ou [diagnóstico](troubleshooting.md) para analisar falhas.

</div>

## Relatórios legíveis por máquina

`format_json_report(plan, operation="plan")` retorna uma string JSON versionada. O CLI aceita `plan --format json` e `apply --format json`; stdout contém um documento e mensagens auxiliares vão para stderr. Texto continua sendo o padrão, com os mesmos códigos de saída.

Valores e identidades físicas são omitidos por padrão. `--include-values` (ou `include_values=True`) inclui valores autorizados da comparação, ocultando recursivamente nomes conhecidos de credenciais. Ausência usa `{"present": false}`; null usa `{"present": true, "value": null}`. Decimais preservam a precisão. Revise texto e código arbitrários antes de compartilhar relatórios.

O relatório inclui declarações, violações iniciais/finais, instabilidade, lotes concluídos e execução parcial. `sources` descreve as fontes externas lidas, com seus grupos e [revisões Git](external-sources.md#revisoes-git); fica vazio sem fontes externas. Escritas concluídas não comprovam commits; DDL pode ter confirmado escritas anteriores. Mensagens nativas, SQL e tracebacks são excluídos. Em caso de falha, o CLI também escreve em stderr a mensagem de erro do Provisioning; para outras exceções, escreve apenas o tipo da exceção. Operações Python preservam suas exceções originais; use `provisioner.last_plan` ao relatar uma falha de apply.

Defaults de schema recebem filtragem conservadora: defaults de Custom Field sem tipo explícito e Property Setters para `default` continuam ocultos mesmo com valores habilitados. Isso evita expor defaults de Password quando o relatório já não tem contexto ativo de metadados.

## JSON schemas offline

`get_schema("manifest")`, `get_schema("selection")`, `get_schema("report")`, `get_schema("source")` (descritor de fonte externa) e `get_schema("sources")` (`bench provisioning sources --format json`) retornam dicionários independentes Draft 2020-12 (`version=1`). Os arquivos canônicos acompanham wheel/sdist em `frappe_provisioning/schemas/` e estão no [repositório raw](https://raw.githubusercontent.com/DEV-ASSESSORIA-TECH/frappe-provisioning/main/frappe_provisioning/schemas/manifest-v1.schema.json). Substitua `manifest` por `selection`, `report`, `source` ou `sources` para os outros schemas; fixe um ref Git revisado quando necessário.

Os schemas verificam a estrutura nativa e preservam um envelope genérico para handlers externos. Existência de DocTypes, permissões, resolução de dependências, relações entre chaves das tabelas e regras dos handlers continuam sendo verificações de runtime. O validador é uma ferramenta opcional, sem dependência em runtime.

## Bloqueio de execução

O CLI adquire um lock consultivo do MariaDB antes da descoberta e do planejamento no `apply`, mantendo-o até commit ou rollback. `--lock-timeout 0` falha imediatamente quando ocupado; um timeout finito e não negativo permite esperar. Valores negativos ou não finitos são erros de uso, rejeitados antes da conexão. `plan` e exportação continuam como leituras sem lock.

Na biblioteca, o contexto é explícito:

```python
from frappe_provisioning.api import Provisioner, execution_lock

with execution_lock(timeout=0):
    try:
        provisioner = Provisioner.from_apps("consumer_app")
        result = provisioner.apply()
        frappe.db.commit()
    except BaseException:
        frappe.db.rollback()
        raise
```

Entre antes das leituras, em uma transação apropriada do consumidor. O contexto não conecta, reinicia transações, altera isolamento, confirma nem desfaz dados. O nome deriva do banco conectado, compartilhado por consumidores e aliases do site. Commits do MariaDB, inclusive DDL, não liberam o lock. Contextos aninhados liberam apenas a própria aquisição; encerrar a conexão também libera locks nativos. Backend incompatível e falhas de aquisição/liberação geram erro explícito.

O bloqueio é cooperativo: não impede outros escritores nem alterações após a verificação. Os limites do rollback após DDL continuam válidos. Consulte [MariaDB GET_LOCK](https://mariadb.com/docs/server/reference/sql-functions/secondary-functions/miscellaneous-functions/get_lock).

## Contrato de armazenamento persistente

`StateStore`, em `frappe_provisioning.state`, define leitura em lote, reservas atômicas e finalização limitada à execução. O backend é compartilhado por todos os consumidores do site e controla transações independentes de estado. Ele rejeita proprietários conflitantes atomicamente e nunca confirma nem desfaz a conexão do provisionamento. Chaves são hashes opacos; valores das declarações não são armazenados.

O app opcional fornece `FrappeStateStore` e o DocType restrito `Provisioning Ownership`. Instalação/migração normal do app instala esse schema; provisionamento nunca o cria implicitamente. O backend inicializa contexto Frappe isolado com usuário e site originais, permissões nativas e conexão própria. O acesso é restrito a System Managers. Um backend externo implementa o mesmo contrato sem registrar o app.

## Ownership opcional

Persistência começa desativada. Configure `provisioning_state_backend` como `"frappe"` no site para usar o backend do app instalado, ou passe `store=custom_store` a `Provisioner` / `Provisioner.from_apps()`. `store=None` explícito desabilita a descoberta nessa instância. Backend desconhecido ou indisponível gera erro.

O responsável é `Source.app`; a posse cobre todo o registro pai e suas tabelas filhas. Recursos managed existentes exigem adoção explícita mesmo sem diferenças; novos recursos managed/default recebem ownership após a decisão transacional. Default preserva existentes sem adotá-los; validate somente lê. Outro consumidor não gerencia um registro com dono. Remover ou mover declarações nunca exclui recursos nem transfere posse silenciosamente.

A biblioteca exige `execution_lock()` antes das leituras do apply com estado, mantendo-o até commit/rollback do consumidor. Planejamento nunca grava estado. O CLI fornece essa fronteira automaticamente. Callbacks nativos reconciliam reservas após commit/rollback, considerando escritas persistidas por DDL. Lotes falhos e tentativas interrompidas ficam pendentes; adoção administrativa explícita resolve casos sem evidência suficiente. O backend não confirma a conexão do consumidor.

Handlers externos implementam `ownership_identity(spec)`, `check_adoption(spec)` e `check_recovery(spec)` para aderir; continuam compatíveis sem armazenamento. A identidade inclui hash lógico estável, hash físico quando existente e token de criação que muda se o registro for substituído. IDs declarativos e caminhos não são chaves de ownership.

Quando o nome físico futuro é conhecido, a identidade também fornece um hash candidato para impedir recriar um registro ausente cuja posse continua com outro consumidor.

O proprietário pode recriar seu registro ausente, mantendo ownership e atualizando o token de criação somente após a finalização. Lotes de schema falhos continuam incertos mesmo quando o registro já tinha dono.

## Capacidade de armazenamento de histórico

`HistoryStore` é uma capacidade pública opcional junto a `StateStore`. Fornece criação durável de execuções, eventos sequenciais, leitura de resultados transacionais pendentes e consultas paginadas `list_runs()` / `get_run()`. `provisioner.history_enabled` indica suporte do backend; `provisioner.history` rejeita backend sem essa capacidade. O backend nativo usa DocTypes restritos `Provisioning Run` e `Provisioning Run Event`, com transações independentes. Eventos são registros separados; a listagem de resumos não carrega relatórios completos. Consultas nunca recuperam nem alteram execuções.

Se a finalização falhar enquanto a exceção original do provisionamento ainda está sendo tratada, o callback acrescenta uma nota sanitizada à mesma exceção. Após um rollback sem esse erro original ativo, a falha de finalização é propagada explicitamente. Uma falha de finalização após commit nunca é propagada por `commit()`, porque as alterações nos recursos já são duráveis: `provisioner.settlement_error` a registra, as reservas afetadas continuam pendentes e exigem adoção explícita, e o CLI informa que as alterações foram confirmadas, com status de saída 1.

Durante um apply, lotes cujas chaves de ownership já foram reservadas pela mesma execução reaproveitam essas reservas em vez de ler e gravar o estado novamente; o lock de execução as mantém estáveis.

### Execução registrada e resultado transacional

Com backend capaz de histórico, `apply`, `adopt` e `recover` confirmados registram usuário, consumidores, observações ordenadas dos lotes e falhas sanitizadas. `last_run_id` identifica a tentativa, incluindo falhas anteriores ao plano. `plan`, exportação e prévias de adoção/recuperação nunca criam histórico. Backends somente `StateStore` continuam suportados sem histórico.

Apply registra `completed` ou `failed` separadamente de `transaction_outcome`. Este permanece `pending` até o consumidor confirmar ou desfazer a transação mantendo `execution_lock()`. `rolled_back_open_transaction` refere-se somente à transação aberta: `schema_attempted` alerta que DDL pode ter persistido escritas anteriores. Adoção/recuperação usam `state_committed` após a transação independente de estado. Essas observações não comprovam atomicidade dos recursos.

Somente uma operação rastreada pode aguardar finalização transacional por conexão. A próxima operação de escrita sob lock marca tentativas abandonadas em andamento como `interrupted`, com resultado transacional `unknown`. Tentativas concluídas/falhas sem resultado observado preservam seu estado de execução e recebem `unknown`. Consultar nunca dispara essa recuperação. Reservas de ownership continuam exigindo adoção ou recuperação explícita; o histórico não as libera.

```python
if provisioner.history_enabled:
    page = provisioner.history.list_runs(consumer="consumer_app", limit=20)
    detail = provisioner.history.get_run(run_id, limit=100, after=0)
```

As consultas retornam dicionários versionados validados por `get_schema("history")`. `list_runs` usa `before=page["next_cursor"]`; `get_run` usa `after=detail["next_event_cursor"]`. Limites: 1–200; encerre quando o cursor for `None`. O backend nativo restringe leituras a System Managers autorizados. Relatórios sempre omitem valores de campos, valores de seletores, SQL, tracebacks e mensagens nativas; habilitar valores no relatório do CLI não os habilita no histórico. Nomes de usuários e referências declarativas continuam sendo metadados operacionais com acesso restrito.

### Retenção do histórico

O histórico cresce a cada apply, adoção e recuperação confirmados, inclusive applies sem alterações. `history.prune_runs(before=..., dry_run=True)` conta as execuções iniciadas antes de um instante UTC (`retention_cutoff(days)` gera um) e as remove com `dry_run=False`, junto com seus eventos. Execuções cujo resultado transacional ainda é `pending` nunca são removidas. O backend nativo exige permissão de exclusão nos dois DocTypes de histórico, concedida a System Manager, e remove em transações independentes e limitadas.

Configure `provisioning_history_retention_days` (número inteiro, no mínimo 1) no site para limpar automaticamente: cada apply, adoção ou recuperação confirmados remove execuções finalizadas mais antigas sob o lock de execução, antes de registrar a própria execução. A retenção começa desativada. Um backend sem `prune_runs()` continua funcionando até a retenção ser configurada; a partir daí, falha explicitamente.
