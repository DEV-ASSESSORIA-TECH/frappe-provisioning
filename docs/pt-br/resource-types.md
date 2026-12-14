# Tipos de recurso

Tipos incluídos no Frappe Provisioning. Aplicações consumidoras podem registrar outros; consultar [arquitetura](architecture.md#handlers).

## `custom_field`

Um Custom Field. A spec utiliza os atributos do DocType Custom Field.

| Atributo | Obrigatório | Significado |
|---|---|---|
| `dt` | sim | DocType que recebe o campo. Identidade. |
| `fieldname` | sim | Nome do campo em minúsculas. Identidade. |
| qualquer outro atributo de Custom Field | não | `label`, `fieldtype`, `options`, `insert_after`, `reqd`, `hidden`, ... |

- Chave: `<dt>-<fieldname>`, o nome do documento Custom Field.
- Aplicado antes dos demais tipos pela ordem padrão (`order` 10).
- Campos criados recebem `is_system_generated`.
- `doctype`, `name` e `is_system_generated` não podem ser declarados.
- Um `fieldname` que corresponde a um campo padrão do DocType causa erro no planejamento.
- Valores dos atributos podem ser texto, número, booleano ou null.
- Os campos personalizados de cada lote são gravados antes da atualização da tabela de cada DocType. No MariaDB, essa alteração confirma a transação.

```json
{
	"type": "custom_field",
	"policy": "managed",
	"spec": {
		"dt": "ToDo",
		"fieldname": "review_note",
		"fieldtype": "Small Text",
		"label": "Review Note",
		"insert_after": "description"
	}
}
```

## `property_setter`

Um Property Setter: substitui uma propriedade de um DocType ou de um de seus campos.

| Atributo | Obrigatório | Significado |
|---|---|---|
| `doc_type` | sim | DocType. Identidade. |
| `field_name` | não | Campo. Identidade. Sem ele, a propriedade pertence ao DocType. |
| `property` | sim | Nome da propriedade na definição de DocField ou DocType. Identidade. |
| `value` | sim | Valor comparado como texto. |
| `property_type` | não | Tipo do campo da propriedade. Por padrão, utiliza o tipo presente na definição de DocField ou DocType. |

- Chave: `<doc_type>-<field_name or "main">-<property>`, o nome do documento Property Setter.
- Aplicado depois dos campos personalizados pela ordem padrão (`order` 20), permitindo configurar propriedades dos campos declarados pelo manifest.
- Property Setters criados recebem `is_system_generated`.
- `value` pode ser texto, número, booleano ou null.
- Um Property Setter existente é localizado por `doc_type`, `field_name` e `property`, ou por seu nome.
- `row_name`, usado nas propriedades de links, ações e estados de DocType, não tem suporte.

```json
{
	"type": "property_setter",
	"policy": "managed",
	"spec": {"doc_type": "ToDo", "field_name": "description", "property": "reqd", "value": 1}
}
```
