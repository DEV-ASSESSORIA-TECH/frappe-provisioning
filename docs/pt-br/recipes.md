# Receitas

Estes manifests usam os handlers nativos. Registre o diretório conforme o [início rápido](quick-start.md); cada exemplo é uma opção separada, não um conjunto para carregar simultaneamente. Teste em site descartável e consulte a [referência dos recursos](resource-types.md) para o contrato completo.

## Defina uma propriedade de um Custom Field declarado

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

## Inicialize um registro preservando edições posteriores

Admita `Role` em `provisioning_document_doctypes`:

```json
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

## Configure um Single

Admita `Print Settings`. Alterar um Single afeta o site; escolha os valores deliberadamente:

```json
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

## Mescle uma tabela filha

Admita `User`. Este exemplo usa o `Administrator` existente somente em site descartável; escolha um usuário de teste existente ao adaptá-lo. Somente a tabela é gerenciada, sem credenciais ou campos de identidade:

```json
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

## Delimite uma chamada incorporada

Dentro de um contexto Frappe inicializado e conectado:

```python
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
```

Somente os consumidores instalados selecionados fornecem manifests, handlers e admissão. Dependências fora da seleção causam erro, sem incluir outros consumidores implicitamente. Use [fontes e handlers explícitos](api.md#configuracao-explicita) quando a descoberta não for adequada; a biblioteca nunca confirma transações automaticamente.
