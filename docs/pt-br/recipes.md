# Receitas

Estes manifests usam os handlers nativos. Registre o diretório conforme o [início rápido](quick-start.md); cada exemplo é uma opção separada, não um conjunto para carregar simultaneamente. Teste em site descartável e consulte a [referência dos recursos](resource-types.md) para o contrato completo.

<div class="admonition tip" markdown>
<p class="admonition-title">Escolha pelo objetivo</p>

- [Defina uma propriedade de um Custom Field declarado](#defina-uma-propriedade-de-um-custom-field-declarado)
- [Inicialize um registro preservando edições posteriores](#inicialize-um-registro-preservando-edicoes-posteriores)
- [Configure um Single](#configure-um-single)
- [Mescle uma tabela filha](#mescle-uma-tabela-filha)
- [Delimite uma chamada incorporada](#delimite-uma-chamada-incorporada)
- [Provisione a partir de um repositório de configuração](#provisione-a-partir-de-um-repositorio-de-configuracao)

</div>

## Defina uma propriedade de um Custom Field declarado

**Quando usar:** Aplicar uma propriedade a um campo criado por outro recurso do mesmo manifest.

```json title="manifests/field-property.json"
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
      "type": "property_setter",
      "depends_on": ["review_note"],
      "spec": {
        "doc_type": "ToDo",
        "field_name": "custom_review_note",
        "property": "bold",
        "value": 1
      }
    }
  ]
}
```

A dependência disponibiliza o campo planejado durante a validação do Property Setter. A prioridade padrão do handler não oferece schema de dependências por si só. Permissões nativas e propriedades válidas continuam obrigatórias.

<div class="admonition success" markdown>
<p class="admonition-title">Resultado esperado</p>

O campo é criado antes do Property Setter; sua propriedade `bold` fica em `1`.

</div>

## Inicialize um registro preservando edições posteriores

**Quando usar:** Criar uma configuração inicial sem sobrescrever edições posteriores.

Admita `Role` em `provisioning_document_doctypes`:

```json title="manifests/initial-role.json"
{
  "resources": [
    {
      "type": "document",
      "policy": "default",
      "spec": {
        "doctype": "Role",
        "identity": {"fields": {"role_name": "Provisioning Reviewer"}},
        "fields": {"desk_access": 1}
      }
    }
  ]
}
```

O nome único do papel localiza o registro. Um registro existente é preservado, inclusive nos atributos declarados. Troque a política para `managed` somente quando aplicações posteriores devem reconciliar esses atributos. Use `validate` quando o registro já deve existir e corresponder à declaração.

<div class="admonition success" markdown>
<p class="admonition-title">Resultado esperado</p>

Se ausente, o papel é criado com `desk_access` igual a `1`; se já existe, permanece intacto.

</div>

## Configure um Single

**Quando usar:** Gerenciar um valor nas configurações de um Single.

Admita `Print Settings`. Alterar um Single afeta o site; escolha os valores deliberadamente:

```json title="manifests/print-settings.json"
{
  "resources": [
    {
      "type": "singleton",
      "policy": "managed",
      "spec": {
        "doctype": "Print Settings",
        "fields": {"with_letterhead": 1}
      }
    }
  ]
}
```

Somente `with_letterhead` é gerenciado. Um Single existe logicamente mesmo antes de persistir valores; por isso `default` o preserva em vez de inicializá-lo.

<div class="admonition success" markdown>
<p class="admonition-title">Resultado esperado</p>

O valor de `with_letterhead` converge para `1`, preservando campos omitidos.

</div>

## Mescle uma tabela filha

**Quando usar:** Adicionar ou atualizar linhas declaradas preservando as demais.

Admita `User`. Este exemplo usa o `Administrator` existente somente em site descartável; escolha um usuário de teste existente ao adaptá-lo. Somente a tabela é gerenciada, sem credenciais ou campos de identidade:

```json title="manifests/user-modules.json"
{
  "policy": "managed",
  "resources": [
    {
      "type": "document",
      "spec": {
        "doctype": "User",
        "identity": {"name": "Administrator"},
        "fields": {},
        "tables": {
          "block_modules": {
            "strategy": "merge",
            "key": ["module"],
            "rows": [{"module": "Core"}]
          }
        }
      }
    }
  ]
}
```

`merge` adiciona chaves ausentes e atualiza atributos declarados, preservando linhas não declaradas. `append` adiciona somente chaves ausentes e preserva inteiramente as linhas existentes. `replace` torna composição e ordem autoritativas e pode remover linhas. Todas exigem opção explícita; tabelas omitidas permanecem intactas. Consulte [tabelas filhas](resource-types.md#tabelas-filhas).

<div class="admonition success" markdown>
<p class="admonition-title">Resultado esperado</p>

A tabela contém uma linha para o módulo `Core`; linhas não declaradas permanecem.

</div>

## Delimite uma chamada incorporada

**Quando usar:** Planejar somente os consumidores escolhidos pelo chamador.

Dentro de um contexto Frappe inicializado e conectado:

```python title="consumer_app/provisioning.py"
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
```

Somente os consumidores instalados selecionados fornecem manifests, handlers e admissão. Dependências fora da seleção causam erro, sem incluir outros consumidores implicitamente. Use [fontes e handlers explícitos](api.md#configuracao-explicita) quando a descoberta não for adequada; a biblioteca nunca confirma transações automaticamente.

<div class="admonition success" markdown>
<p class="admonition-title">Resultado esperado</p>

`plan()` considera apenas os apps selecionados e não escreve no site.

</div>

## Provisione a partir de um repositório de configuração

**Quando usar:** Manter a configuração de um ambiente num repositório próprio, em vez de num app consumidor.

Faça checkout do repositório no servidor, por exemplo em `/srv/provisioning/production`, com um descritor na raiz:

```json title="/srv/provisioning/production/provisioning.json"
{
	"format_version": 1,
	"name": "production",
	"groups": [{"path": "core"}],
	"document_doctypes": ["Role"]
}
```

```json title="/srv/provisioning/production/core/roles/reviewer.json"
{
	"policy": "default",
	"resources": [
		{
			"type": "document",
			"id": "role-reviewer",
			"spec": {
				"doctype": "Role",
				"identity": {"fields": {"role_name": "Document Reviewer"}},
				"fields": {"desk_access": 1}
			}
		}
	]
}
```

Liste o diretório no site, inspecione-o e planeje:

```bash
bench --site <site> set-config -p provisioning_sources '[{"path": "/srv/provisioning/production"}]'
bench --site <site> provisioning sources
bench --site <site> provisioning plan
```

<div class="admonition success" markdown>
<p class="admonition-title">Resultado esperado</p>

`sources` lista `core: 1 manifest(s)` e o commit em checkout. O plano começa com a linha da fonte e cria o Role, declarado em `production:core/roles/reviewer.json#0`. Veja [fontes externas](external-sources.md) para grupos, apps exigidos e convenções.

</div>

## Exporte uma configuração existente

**Quando usar:** Capturar campos selecionados de um site e revisar um manifest antes de incorporá-lo ao consumidor. Este exemplo utiliza o campo e o ToDo já criados no início rápido.

```json title="selection.json"
{
  "resources": [
    {
      "id": "review_note",
      "type": "custom_field",
      "selector": {"dt": "ToDo", "fieldname": "custom_review_note"},
      "fields": ["fieldtype", "label"]
    },
    {
      "type": "document",
      "depends_on": ["review_note"],
      "selector": {"doctype": "ToDo", "identity": {"name": "provisioning-demo-review"}},
      "fields": ["description", "custom_review_note"]
    }
  ]
}
```

```bash title="Bench"
bench --site <site> provisioning export --selection selection.json --policy managed --output manifest.json
```

Sem `--output`, stdout contém somente JSON. Arquivos existentes exigem `--force`; o arquivo de seleção não pode ser sobrescrito. A exportação não altera o site nem confirma/desfaz transações.

**Resultado esperado:** `manifest.json` contém apenas as declarações e campos selecionados, com política explícita. Revise conteúdo e identidades, distribua o arquivo pelo consumidor e configure sua admissão antes de aplicar. A [API de exportação](api.md#exportacao-explicita) cobre os quatro tipos e tabelas filhas. Texto, código e JSON arbitrários exigem revisão humana para evitar compartilhar segredos.

<div class="admonition tip" markdown>
<p class="admonition-title">Continue daqui</p>

Consulte o [formato dos manifests](manifest-format.md) para políticas e dependências e a [API Python](api.md) para configuração explícita.

</div>

## Adote um recurso existente

Adicione um `id` à declaração, revise o manifest e visualize a adoção:

```bash
bench --site SITE provisioning adopt --resource consumer_app:setting
bench --site SITE provisioning adopt --resource consumer_app:setting --apply
```

Os comandos exigem System Manager e permissões nativas de leitura/escrita no registro e nos campos selecionados. A confirmação mantém o lock e altera somente ownership. Não modifica valores nem transfere posse de outro consumidor. Na API, use `provisioner.adopt("consumer_app:setting")` e confirme com `dry_run=False` dentro de `execution_lock()`, sem escritas pendentes nos recursos. A metadata de adoção persiste independentemente de rollback posterior nos recursos.

`--format json` emite relatório versionado de adoção; `get_schema("adoption")` retorna seu schema offline. A prévia não grava estado. Managed existentes sem diferenças e Singles também exigem adoção.

Ao habilitar o estado persistente em um site existente, selecione todos os recursos que só aguardam a primeira adoção em vez de listar cada ID:

```bash
bench --site SITE provisioning adopt --pending --app consumer_app
bench --site SITE provisioning adopt --pending --app consumer_app --apply
```

`--pending` vem de um plano somente leitura e nunca inclui ownership de outro consumidor, registros substituídos ou pendentes; esses continuam como decisões individuais. O comando falha enquanto algum desses recursos não tiver `id`, listando as declarações a corrigir. Sem `--app`, cobre todos os consumidores instalados. A confirmação seleciona os recursos dentro do lock de execução. Na API, use `provisioner.adoption_candidates()`.

## Consultar histórico de execuções

Com histórico persistente habilitado, consulte execuções sem carregar manifests nem alterar seus estados:

```bash
bench --site SITE provisioning history list --app consumer_app --limit 20 --format json
bench --site SITE provisioning history show RUN_ID --limit 100 --after 0 --format json
```

Use `next_cursor` com `list --before`, e `next_event_cursor` com `show --after`. Texto é o padrão. JSON contém um único documento versionado, inclusive nas falhas tratadas de consulta; mensagens nativas são omitidas. Consulte o [contrato de histórico](api.md) para capacidades dos backends e resultados transacionais.

Conte e depois remova as execuções finalizadas com mais de 90 dias; as pendentes são mantidas:

```bash
bench --site SITE provisioning history prune --older-than-days 90
bench --site SITE provisioning history prune --older-than-days 90 --apply
```

Configure `provisioning_history_retention_days` no site para aplicar a mesma retenção automaticamente a cada operação confirmada. Consulte [retenção do histórico](api.md#retencao-do-historico).
