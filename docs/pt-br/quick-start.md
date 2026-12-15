# Início rápido

Provisione um Custom Field e um ToDo dependente, depois confirme a idempotência. Use um site descartável de desenvolvimento e um [Bench Frappe compatível](compatibility.md), com MariaDB e Redis em execução. Execute os comandos a partir do diretório do Bench.

## Instale o app coordenador

```bash
bench get-app --branch v0.3.0 https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench new-site provisioning-demo.localhost
bench --site provisioning-demo.localhost install-app frappe_provisioning
```

O Bench solicita credenciais do banco e do Administrator. Se já houver um site descartável, use-o em vez de `new-site`. Este guia usa a release publicada no Git; a [instalação](index.md#instalacao) também descreve wheel e biblioteca incorporada.

## Crie um consumidor

```bash
bench new-app provisioning_demo
bench --site provisioning-demo.localhost install-app provisioning_demo
mkdir -p apps/provisioning_demo/provisioning_demo/manifests
```

Responda às perguntas de metadados do app com valores de demonstração. Um consumidor instalado existente pode substituir `provisioning_demo`; os caminhos dos manifests são relativos ao pacote Python que contém `hooks.py`.

Adicione estes hooks em `apps/provisioning_demo/provisioning_demo/hooks.py`:

```python
provisioning_manifests = ["manifests"]
provisioning_document_doctypes = ["ToDo"]
```

A admissão permite ao handler trabalhar com ToDo, sem conceder permissões nativas. Limpe o cache após alterar hooks em um site existente:

```bash
bench --site provisioning-demo.localhost clear-cache
```

## Declare a configuração

Crie `apps/provisioning_demo/provisioning_demo/manifests/review.json`:

```json
{
  "policy": "managed",
  "resources": [
    {
      "id": "review_note",
      "type": "custom_field",
      "spec": {
        "dt": "ToDo",
        "fieldname": "custom_review_note",
        "fieldtype": "Small Text",
        "label": "Review Note"
      }
    },
    {
      "id": "review_task",
      "type": "document",
      "depends_on": ["review_note"],
      "spec": {
        "doctype": "ToDo",
        "identity": {"name": "provisioning-demo-review"},
        "fields": {
          "description": "Review declarative configuration",
          "custom_review_note": "ready"
        }
      }
    }
  ]
}
```

## Planeje, aplique e verifique

```bash
bench --site provisioning-demo.localhost provisioning plan
bench --site provisioning-demo.localhost provisioning apply
bench --site provisioning-demo.localhost provisioning plan
```

Em um site limpo, o primeiro plano propõe duas criações sem gravar dados. A aplicação cria o campo antes do documento dependente. O plano final não tem criações, atualizações ou violações. Abra ToDo no Desk para conferir o registro e o campo; uma segunda aplicação não escreve enquanto esse estado estiver estável.

Alterar `custom_review_note` no ToDo gerenciado faz o próximo plano propor uma atualização. `default` preserva registros existentes; `validate` informa divergências e bloqueia a aplicação. Consulte as [receitas](recipes.md) e [políticas](manifest-format.md#politicas).

O CLI controla seu commit/rollback final. DDL do MariaDB pode confirmar escritas anteriores mesmo na falha; essa execução não é uma migração de schema atômica. Consulte o [diagnóstico](troubleshooting.md) antes de repetir uma aplicação parcial.

Para uso incorporado, dispense a instalação do Provisioning como app e siga a [instalação da biblioteca](index.md#biblioteca-incorporada). Os mesmos hooks e manifest funcionam com `Provisioner.from_apps("provisioning_demo")`; o consumidor controla o contexto conectado e a transação.
