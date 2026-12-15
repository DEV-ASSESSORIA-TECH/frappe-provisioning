# API Python

Frappe Provisioning é uma biblioteca com um app Frappe opcional para coordenação. Handlers nativos exigem site Frappe inicializado e conectado. O chamador controla conexão, permissões e transações.

## Hooks dos consumidores selecionados

```python
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

A seleção lê apenas apps instalados selecionados, na ordem de instalação. Sem argumentos, seleciona todos. Handlers nativos ficam disponíveis mesmo sem instalar o app Provisioning. Caminhos idênticos são consolidados; implementações conflitantes falham. Dependências fora da seleção falham antes das leituras dos handlers.

`plan()` não escreve. `apply()` recarrega manifests e calcula um plano novo; não gerencia conexões nem chama commit/rollback por conta própria. O retorno é `Plan`, incluindo violações e recursos instáveis. Violações bloqueiam a aplicação. Alterações de schema MariaDB mantêm limites nativos de commit implícito.

## Configuração explícita

```python
from pathlib import Path
from frappe_provisioning.api import ManifestSource, Provisioner, default_handlers

provisioner = Provisioner(
    manifests=[ManifestSource("consumer_app", Path(__file__).parent, ("manifests",))],
    handlers=default_handlers(admitted_doctypes=["ToDo"]),
)
```

`ManifestSource(app, root, paths)` identifica o namespace do consumidor, a raiz permitida e arquivos JSON ou diretórios relativos. Arquivos de diretório carregam por nome. Caminhos e links simbólicos não podem escapar da raiz; a leitura verifica novamente esse limite. A configuração explícita não descobre hooks.

`default_handlers()` retorna instâncias novas dos handlers de custom field, property setter, document e singleton. A admissão explícita começa vazia e não concede permissões nativas. Handlers próprios são fornecidos como instâncias indexadas pelo tipo de recurso.

Handlers de documentos aceitam `admitted_doctypes=` e oferecem `set_admitted_doctypes()` para configuração pelas fábricas. O construtor legado sem argumentos mantém admissão por hooks. Fábricas configuram instâncias novas, incluindo subclasses com construtores sem argumentos.

## Coordenação

Comandos Bench do app e `engine.plan()` / `engine.apply()` coordenam todos os consumidores instalados. Consumidores incorporados escolhem acionamento e escopo. Um conjunto de recursos deve ter um coordenador; instalar o app não executa provisionamento automaticamente. Chamadas explícitas sobrepostas permanecem responsabilidade do chamador.

## Diagnóstico de execução

`Provisioner.last_plan` é o plano da última tentativa de apply. Ele é reiniciado antes do planejamento, permanece `None` se o planejamento falhar e continua disponível quando a execução provoca uma exceção. Exceções preservam seus tipos nativos. Um apply concluído retorna esse mesmo plano; chamar apenas `plan()` não o substitui.

Antes da execução, `Plan.execution` e `Plan.applied` são `None`. A execução inicia `applied` como lista vazia e o atualiza após cada lote concluído. `Plan.execution` é um `ExecutionState`, também exportado por `frappe_provisioning.api`: `status` é running/completed/failed, `stage` é preflight/apply/verify, `current_batch` identifica os recursos naquela etapa e `schema_attempted` registra conservadoramente tentativas de handlers que alteram schema. Completed significa que a execução terminou; consultar `unstable` para diferenças.

`applied` descreve escritas concluídas, não commits confirmados. Se um lote falha internamente, suas escritas individuais são desconhecidas: lotes anteriores permanecem em `applied` e o lote com falha fica identificado sem afirmar que tudo ou nada foi escrito. `final_violations` registra falhas de validate após escritas; `violations` inicial permanece inalterado.

O CLI informa lotes concluídos, a etapa da falha e o lote atual. Rollback alcança somente a transação aberta. Após tentativas de schema, metadados e escritas anteriores podem permanecer confirmados mesmo se DDL falhar. A biblioteca não adiciona commit, rollback nem compensação e preserva a ordem de dependências. Hooks nativos e handlers externos também podem executar commit; `schema_attempted` falso não garante atomicidade.
