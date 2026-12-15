# Tipos de recurso

Tipos incluídos no Frappe Provisioning. Aplicações consumidoras podem registrar outros; consultar [arquitetura](architecture.md#handlers).

<div class="grid" markdown>

<div class="card" markdown>

**Custom Field**

Adicione um campo a um DocType existente.

[`custom_field`](#custom_field)

</div>

<div class="card" markdown>

**Property Setter**

Altere uma propriedade de campo ou DocType.

[`property_setter`](#property_setter)

</div>

<div class="card" markdown>

**Documento**

Crie ou reconcilie um registro e suas tabelas filhas.

[`document`](#document)

</div>

<div class="card" markdown>

**Single**

Configure os campos de um DocType de documento único.

[`singleton`](#singleton)

</div>

</div>

## `custom_field`

Um Custom Field. A spec utiliza os atributos do DocType Custom Field.

| Atributo                                | Obrigatório | Significado                                                            |
| --------------------------------------- | ----------- | ---------------------------------------------------------------------- |
| `dt`                                    | sim         | DocType que recebe o campo. Identidade.                                |
| `fieldname`                             | sim         | Nome do campo em minúsculas. Identidade.                               |
| qualquer outro atributo de Custom Field | não         | `label`, `fieldtype`, `options`, `insert_after`, `reqd`, `hidden`, ... |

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

| Atributo        | Obrigatório | Significado                                                                                                                                                                    |
| --------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `doc_type`      | sim         | DocType. Identidade.                                                                                                                                                           |
| `field_name`    | não         | Campo. Identidade. Sem ele, a propriedade pertence ao DocType.                                                                                                                 |
| `property`      | sim         | Nome da propriedade na definição de DocField ou DocType. Identidade.                                                                                                           |
| `value`         | sim         | Valor comparado como texto.                                                                                                                                                    |
| `property_type` | não         | Tipo do campo da propriedade. Por padrão, utiliza o tipo presente na definição de DocField ou DocType. Null e vazio significam não especificado e não limpam o tipo existente. |

- Chave: `<doc_type>-<field_name or "main">-<property>`, o nome do documento Property Setter.
- Aplicado depois dos campos personalizados pela ordem padrão (`order` 20), permitindo configurar propriedades dos campos declarados pelo manifest.
- Property Setters criados recebem `is_system_generated`.
- `value` pode ser texto, número, booleano ou null.
- Um Property Setter existente é localizado por `doc_type`, `field_name` e `property`, ou por seu nome.
- `row_name`, usado nas propriedades de links, ações e estados de DocType, não tem suporte.
- Propriedades de armazenamento de um campo (`fieldtype`, `length`, `precision`, `default`, `unique`, `search_index`) definem sua coluna e seus índices. Cada lote contíguo grava seus Property Setters e depois altera uma vez cada tabela cuja definição efetiva de coluna mudou. No MariaDB a alteração confirma a transação. Lotes sem essa mudança não alteram tabelas.
- A troca de tipo de campo precisa ficar em um grupo permitido pelo Customize Form (`Data` e `Small Text`, `Currency`, `Float` e `Percent`, ...). Um tipo ou `length` que estreita a coluna falha enquanto houver valores armazenados maiores que o novo tamanho, contado em caracteres. Essas verificações executam no planejamento e novamente antes da escrita do lote.
- Versões do Frappe em que criar um Property Setter apaga todos os Property Setters do DocType com a mesma propriedade também apagam os de campo e de linha quando um Property Setter de DocType é criado. Nessas versões, criar um Property Setter de DocType falha no planejamento se esses Property Setters existirem, e eles são listados. A detecção usa a função nativa de exclusão, não o número da versão.

```json
{
	"type": "property_setter",
	"policy": "managed",
	"spec": {"doc_type": "ToDo", "field_name": "description", "property": "reqd", "value": 1}
}
```

## `document`

Cria e configura parcialmente documentos comuns pelo ORM nativo com `insert()` e `save()`.

<div class="admonition note" markdown>
<p class="admonition-title">Admissão não é permissão</p>

Aplicações consumidoras admitem DocTypes por `provisioning_document_doctypes` em `hooks.py`. `Provisioner.from_apps()` combina admissão apenas dos apps selecionados; handlers explícitos recebem admissão por `default_handlers(admitted_doctypes=...)`. Nenhum DocType é admitido por padrão. A admissão não concede permissões.

</div>

```python
provisioning_document_doctypes = ["Role"]
```

```json
{
  "type": "document",
  "id": "reviewer_role",
  "policy": "managed",
  "spec": {
    "doctype": "Role",
    "identity": {"fields": {"role_name": "Document Reviewer"}},
    "fields": {"desk_access": 1}
  }
}
```

| Atributo   | Obrigatório | Significado                                                                            |
| ---------- | ----------- | -------------------------------------------------------------------------------------- |
| `doctype`  | sim         | DocType pai admitido e persistido. Singles, DocTypes filhos e virtuais são rejeitados. |
| `identity` | sim         | Exatamente uma das opções `{"name": "..."}` ou `{"fields": {...}}` não vazia.          |
| `fields`   | sim         | Objeto com campos comuns a gerenciar; um objeto vazio é permitido.                     |
| `tables`   | não         | Estratégias explícitas de tabelas filhas; consultar [tabelas filhas](#tabelas-filhas). |

### Identidade e execução

- Chave: representação JSON determinística do DocType e da identidade. IDs das declarações permanecem independentes. Documentos existentes selecionados por várias declarações são rejeitados antes das escritas, inclusive com seletores ou políticas diferentes.
- Ordem padrão do handler: 100. Dependências explícitas têm precedência.
- Um nome explícito é enviado para `insert(set_name=...)` nativo. Identificadores podem utilizar um ou vários campos escalares, inclusive em DocTypes com nomes gerados. Nenhum resultado significa ausente; um significa encontrado; vários causam erro.
- Identificadores não podem ser null, vazios, listas ou objetos. Campos JSON, Code e Text Editor não podem identificar documentos.
- Na criação, identificadores são combinados com `fields`. Valores duplicados conflitantes são inválidos. Identificadores existentes são excluídos das atualizações.
- A busca verifica a permissão de leitura do DocType, localiza até dois resultados globais e verifica a leitura de cada documento. Um resultado inacessível causa erro em vez de parecer ausente.
- Permissões de leitura dos campos são verificadas antes de incluir valores nos relatórios. Permissões nativas de criação/escrita e validações de ciclo de vida permanecem ativas. Nenhuma flag de ignorar permissões, links ou campos obrigatórios é definida.
- Somente campos declarados fora da identidade e com diferenças são atualizados. Campos e tabelas omitidos são preservados. Regras de políticas e estabilidade são mantidas.
- Um documento que aparece antes da criação ou desaparece antes da atualização causa erro. A busca por identidade não cria restrições de unicidade nem serializa execuções simultâneas.

### Campos e comparação

Somente campos de dados editáveis e não virtuais presentes no schema efetivo de planejamento são aceitos. Campos desconhecidos, metadados de controle (`name`, `docstatus`, `owner`, timestamps, vínculos de parentesco e atributos privados), campos somente leitura, Password e elementos de layout são rejeitados. Tabelas utilizam o atributo separado `tables`.

| Tipos de campo                                                                                                                                                                             | Valores declarados e comparação                                                                                                                                                                       |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Data, Small Text, Text, Long Text, Text Editor, Markdown Editor, HTML Editor, Code, Select, Link, Dynamic Link, Attach, Attach Image, Signature, Color, Barcode, Autocomplete, Phone, Icon | Textos ou null; sem conversão escalar para texto.                                                                                                                                                     |
| Int (incluindo tamanho bigint nativo)                                                                                                                                                      | Números JSON integrais ou null; armazenamento numérico normalizado.                                                                                                                                   |
| Float, Currency, Percent, Duration, Rating                                                                                                                                                 | Números JSON finitos ou null; armazenamento decimal nativo comparado com precisão Decimal.                                                                                                            |
| Check                                                                                                                                                                                      | Booleano, 0, 1 ou null; null é normalizado para 0.                                                                                                                                                    |
| Date                                                                                                                                                                                       | Data ISO textual ou null.                                                                                                                                                                             |
| Datetime                                                                                                                                                                                   | Data e hora ISO textual sem fuso, ou null; separadores `T` e espaço são equivalentes.                                                                                                                 |
| Time                                                                                                                                                                                       | Hora ISO textual sem fuso, dentro de um dia, ou null.                                                                                                                                                 |
| JSON                                                                                                                                                                                       | Qualquer valor JSON finito com tipos preservados; texto JSON armazenado é decodificado. A ordem das chaves é irrelevante, a ordem das listas importa e um valor declarado substitui o campo completo. |

A leitura numérica utiliza projeções textuais autorizadas e restritas ao documento para evitar conversão do driver para float antes da comparação Decimal. A gravação continua em insert/save pelo ORM; arredondamentos nativos são reportados como instabilidade.

Nulls numéricos e textos numéricos vazios armazenados são normalizados para zero na comparação. Textos numéricos lidos do armazenamento são interpretados; manifests continuam exigindo números JSON. Arredondamentos, sanitizações e mudanças de controllers ao salvar são reportados pela verificação de estabilidade quando ainda há diferenças.

A validação estrutural ocorre no carregamento dos manifests. Admissão, metadados, tipos de valores e permissões de leitura são verificados no planejamento, após validar o grafo e antes das escritas; são verificados novamente na aplicação. Validações nativas de obrigatoriedade, links, seleção e controllers ocorrem em insert/save. O plano sem escritas não simula esses hooks.

O campo pode existir no site ou ser declarado por um recurso `custom_field` ancestral em uma dependência explícita. Alterações planejadas de `property_setter` desses ancestrais também afetam a validação. Consultar [dependências de schema](manifest-format.md#dependencias-de-schema) para escopo e limites.

### Tabelas filhas

Declarar tabelas em `spec.tables` opcional, separado de `fields`. Este fragmento gerencia a tabela editável `User.block_modules`:

```json
{
  "tables": {
    "block_modules": {
      "strategy": "merge",
      "key": ["module"],
      "rows": [{"module": "Core"}]
    }
  }
}
```

Cada tabela exige `strategy`, uma lista `key` não vazia e uma lista `rows`. Chaves identificam linhas dentro da tabela e do pai; vários campos formam uma identidade composta. Toda linha declarada ou existente precisa de chaves escalares não vazias e não null. Chaves normalizadas duplicadas em qualquer lado causam erro antes das escritas.

| Estratégia | Linhas existentes                                                                      | Linhas ausentes | Ordem                                                |
| ---------- | -------------------------------------------------------------------------------------- | --------------- | ---------------------------------------------------- |
| `replace`  | Remove linhas ausentes do manifest; atualiza campos declarados das linhas reconhecidas | Adiciona        | Ordem do manifest                                    |
| `merge`    | Atualiza campos declarados das linhas reconhecidas; preserva linhas não declaradas     | Adiciona        | Ordem existente; novas ao final na ordem do manifest |
| `append`   | Preserva linhas reconhecidas, inclusive valores declarados diferentes                  | Adiciona        | Ordem existente; novas ao final na ordem do manifest |

- Nenhuma estratégia é inferida. Tabela omitida permanece intacta. `rows` vazio limpa somente com `replace` explícito; não altera linhas em `merge` ou `append`.
- Linhas reconhecidas preservam nomes nativos e atributos não declarados, inclusive em `replace`. Chaves não são atualizadas; uma chave diferente representa outra linha.
- `Table` e `Table MultiSelect` utilizam o DocType filho definido nos metadados. DocTypes filhos não exigem admissão separada nem podem ser provisionados diretamente.
- Tabelas e campos filhos declarados precisam ser editáveis, persistidos e legíveis. Níveis de permissão do campo pai e permissões dos campos filhos herdadas do pai são verificados. Tabelas aninhadas, atributos privados/de controle e tipos não suportados são rejeitados.
- `name`, `idx`, `parent`, `parenttype` e `parentfield` são gerenciados pelo framework. Seletores utilizam campos comuns, não nomes gerados das linhas.
- Um campo não pode aparecer em `fields` e `tables` simultaneamente. Listas JSON escalares continuam sendo valores JSON completos e não acionam estratégias de tabelas.
- `default` preserva o pai existente e suas tabelas. `managed` aplica a estratégia; `validate` verifica o resultado exigido. Em `append`, valores diferentes em linhas existentes não geram atualizações nem violações.
- Relatórios mostram inclusões, alterações de campos declarados, remoções e ordem de substituição por chaves das linhas. Atributos não gerenciados são excluídos.
- Criação, atualização e verificação de estabilidade utilizam o mesmo reconciliador. O handler relê o pai na aplicação, edita os objetos filhos e executa um insert/save do pai. Validações nativas de obrigatoriedade, links, seleção e controllers são aplicadas aos filhos.
- O ORM controla a concorrência a partir da leitura durante a aplicação. Um plano não reserva linhas nem fornece isolamento por snapshot; `replace` explícito permanece autoritativo sobre a tabela lida na aplicação.

Campos de tabela do pai e campos de dados filhos podem ser fornecidos por dependências explícitas de schema. Chaves de linhas filhas precisam existir com o mesmo tipo de armazenamento. Alterações nativas de controllers em valores gerenciados ou na ordem de substituição são reportadas como instabilidade.

## `singleton`

Configura um DocType Single persistido por `frappe.get_doc(doctype)` e um `save()` nativo. A admissão utiliza o mesmo hook `provisioning_document_doctypes` de `document`.

```python
provisioning_document_doctypes = ["Print Settings"]
```

```json
{
  "type": "singleton",
  "id": "print_settings",
  "policy": "managed",
  "spec": {
    "doctype": "Print Settings",
    "fields": {"with_letterhead": 1}
  }
}
```

- Chave: nome do DocType. O atributo `identity` não é aceito. Declarações duplicadas do mesmo Single são rejeitadas entre manifests e aplicações.
- Somente Singles persistidos são aceitos. DocTypes comuns, filhos e virtuais são rejeitados.
- `fields` é obrigatório e pode ser vazio; `tables` opcional utiliza o mesmo [contrato de tabelas filhas](#tabelas-filhas).
- O handler reutiliza validação e normalização de campos, reconciliação de linhas, permissões nativas de leitura/escrita e verificação de estabilidade dos documentos.
- Um Single existe logicamente mesmo sem entradas no armazenamento. O planejamento carrega os padrões nativos sem salvar.
- `managed` atualiza campos e tabelas declarados com diferenças; `validate` reporta violações; `default` preserva o Single lógico existente, inclusive com armazenamento vazio. Não há ação de criação.
- Campos e tabelas omitidos são preservados. Alterações escalares e filhas compartilham um save do pai e a transação do chamador; o handler não executa commit.
- Controllers nativos podem modificar valores ou ter efeitos colaterais. Aplicam-se os mesmos limites de estabilidade e transação dos documentos.

## Permissões de leitura dos registros de schema

O planejamento de Custom Field e Property Setter exige permissão nativa de leitura do DocType antes da busca. Registros existentes exigem permissão de leitura do documento e de cada campo consultado, incluindo `property_type` usado internamente. Um registro inacessível provoca `PermissionError`; nunca é tratado como ausente. Permissões nativas de insert/save permanecem obrigatórias. Ownership é independente destas verificações e permanece no roadmap.

Propriedades de Property Setter precisam existir na definição nativa de DocField ou DocType mesmo com `property_type` explícito. O campo-alvo precisa existir no schema de planejamento: um Custom Field futuro exige ancestral de dependência explícito. O alvo real é verificado novamente antes de create/update; declarações inválidas não podem produzir setters sem uso silenciosamente.

<div class="admonition tip" markdown>
<p class="admonition-title">Continue daqui</p>

Escolha um [manifest das receitas](recipes.md) ou consulte [diagnóstico](troubleshooting.md) se uma declaração for rejeitada.

</div>
