# Início rápido

Crie um Custom Field, preencha esse campo em um ToDo dependente e confirme a idempotência.

<div class="admonition note" markdown>
<p class="admonition-title">Antes de começar</p>

Use um **site descartável**, um [Bench Frappe compatível](compatibility.md), MariaDB e Redis em execução. Execute os comandos no diretório do Bench. Este percurso utiliza o **app coordenador**; o [modo incorporado](index.md#biblioteca-incorporada) usa os mesmos manifests.

</div>

<span id="instale-o-app-coordenador"></span>

## 01 · Instale o app coordenador

```bash title="Bench"
bench get-app --branch v0.3.0 https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench new-site provisioning-demo.localhost
bench --site provisioning-demo.localhost install-app frappe_provisioning
```

O Bench solicita credenciais do banco e do Administrator. Se já houver um site descartável, use-o em vez de `new-site`. Este guia usa a release publicada no Git; a [instalação](index.md#instalacao) também descreve wheel e biblioteca incorporada.

<span id="crie-um-consumidor"></span>

## 02 · Crie um consumidor

```bash title="Bench"
bench new-app provisioning_demo
bench --site provisioning-demo.localhost install-app provisioning_demo
mkdir -p apps/provisioning_demo/provisioning_demo/manifests
```

Responda às perguntas de metadados do app com valores de demonstração. Um consumidor instalado existente pode substituir `provisioning_demo`; os caminhos dos manifests são relativos ao pacote Python que contém `hooks.py`.

Adicione estes hooks em `apps/provisioning_demo/provisioning_demo/hooks.py`:

```python title="apps/provisioning_demo/provisioning_demo/hooks.py"
provisioning_manifests = ["manifests"]
provisioning_document_doctypes = ["ToDo"]
```

A admissão permite ao handler trabalhar com ToDo, sem conceder permissões nativas. Limpe o cache após alterar hooks em um site existente:

```bash title="Bench"
bench --site provisioning-demo.localhost clear-cache
```

<span id="declare-a-configuracao"></span>

## 03 · Declare a configuração

Crie `apps/provisioning_demo/provisioning_demo/manifests/review.json`:

```json title="apps/provisioning_demo/provisioning_demo/manifests/review.json"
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

<span id="planeje-aplique-e-verifique"></span>

## 04 · Planeje, aplique e verifique

```bash title="Bench"
bench --site provisioning-demo.localhost provisioning plan
bench --site provisioning-demo.localhost provisioning apply
bench --site provisioning-demo.localhost provisioning plan
```

<div class="admonition success" markdown>
<p class="admonition-title">Como saber que funcionou</p>

Em um site limpo, o primeiro plano propõe duas criações sem gravar dados. A aplicação cria o campo antes do documento dependente. O plano final não tem criações, atualizações ou violações. Abra ToDo no Desk para conferir o registro e o campo; uma segunda aplicação não escreve enquanto esse estado estiver estável.

</div>

Alterar `custom_review_note` no ToDo gerenciado faz o próximo plano propor uma atualização. `default` preserva registros existentes; `validate` informa divergências e bloqueia a aplicação. Consulte as [receitas](recipes.md) e [políticas](manifest-format.md#politicas).

<div class="admonition warning" markdown>
<p class="admonition-title">Limite transacional</p>

O CLI controla seu commit/rollback final. DDL do MariaDB pode confirmar escritas anteriores mesmo na falha; essa execução não é uma migração de schema atômica. Consulte o [diagnóstico](troubleshooting.md) antes de repetir uma aplicação parcial.

</div>

Para uso incorporado, dispense a instalação do Provisioning como app e siga a [instalação da biblioteca](index.md#biblioteca-incorporada). Os mesmos hooks e manifest funcionam com `Provisioner.from_apps("provisioning_demo")`; o consumidor controla o contexto conectado e a transação.

<div class="admonition tip" markdown>
<p class="admonition-title">Continue daqui</p>

Adapte uma [receita](recipes.md) ou veja [integração CI/CD](ci-cd-integration.md) para verificar convergência na sua esteira.

</div>
