# Formato dos manifests

Um manifest é um arquivo JSON distribuído por uma aplicação consumidora.

<div class="admonition tip" markdown>
<p class="admonition-title">Leitura da declaração</p>

`type` escolhe o handler, `policy` determina como reagir ao estado encontrado e `spec` define a configuração. Use `id` e `depends_on` para pré-requisitos explícitos.

</div>

## Declaração de manifests

No `hooks.py` da aplicação consumidora:

```python title="consumer_app/hooks.py"
provisioning_manifests = ["manifests"]
```

Cada entrada é um caminho relativo ao pacote da aplicação, o diretório que contém `hooks.py`:

- diretório: todos os arquivos `*.json` contidos nele, em ordem de nome, sem recursão;
- arquivo: somente esse arquivo.

Os caminhos devem ser textos e permanecer dentro do pacote da aplicação. Cada arquivo encontrado é resolvido e verificado na descoberta e antes da leitura, incluindo links simbólicos dentro dos diretórios. Os arquivos são lidos em UTF-8.

As aplicações são lidas na ordem de instalação.

Manifests também podem ficar fora de qualquer app, num diretório listado na configuração do site. Veja [fontes externas](external-sources.md) para o descritor, os grupos recursivos e as convenções de repositório.

## Estrutura

```json title="manifests/example.json"
{
	"policy": "managed",
	"resources": [
		{
			"type": "<resource type>",
			"policy": "default",
			"spec": {}
		}
	]
}
```

| Atributo     | Nível    | Obrigatório                  | Significado                                                                                |
| ------------ | -------- | ---------------------------- | ------------------------------------------------------------------------------------------ |
| `resources`  | manifest | sim                          | Lista de recursos.                                                                         |
| `policy`     | manifest | não                          | Política dos recursos que não definem uma.                                                 |
| `type`       | recurso  | sim                          | Tipo de recurso com handler registrado.                                                    |
| `policy`     | recurso  | quando o manifest não define | Política deste recurso.                                                                    |
| `spec`       | recurso  | sim                          | Atributos do recurso; seu significado é definido pelo handler.                             |
| `id`         | recurso  | não                          | ID da declaração com escopo por aplicação, independente da chave do handler.               |
| `depends_on` | recurso  | não                          | Lista de IDs de pré-requisitos; consultar [dependências](#ids-de-recursos-e-dependencias). |

Atributos desconhecidos causam erro.

## Políticas

| Política   | Recurso ausente | Recurso diferente                | Recurso correspondente |
| ---------- | --------------- | -------------------------------- | ---------------------- |
| `default`  | cria            | nenhuma ação                     | nenhuma ação           |
| `managed`  | cria            | atualiza os atributos diferentes | nenhuma ação           |
| `validate` | violação        | violação                         | nenhuma ação           |

Os handlers definem as [regras de comparação](architecture.md#comparacao). Os handlers incluídos comparam atributos declarados fora da identidade como texto, com `null` equivalente a `""` e `true` equivalente a `1`.

## Validação

Todos os manifests são validados antes do planejamento. Os erros são apresentados em conjunto, com sua origem (`app:path#index`). Um manifest é inválido quando:

- não é JSON válido ou não é um objeto JSON;
- contém atributos desconhecidos;
- utiliza um tipo de recurso ou política desconhecidos;
- tem uma spec rejeitada pelo handler; consultar as regras de identidade de cada handler;
- declara um recurso já declarado em outro local, com o mesmo tipo e chave.

## IDs de recursos e dependências

O `id` opcional identifica uma declaração dentro da aplicação consumidora, entre manifests e tipos de recurso. Não substitui a chave do handler nem o nome do documento.

- IDs começam com uma letra ASCII ou número. Os demais caracteres podem ser letras ASCII, números, `_`, `-` ou `.`.
- `depends_on` é uma lista opcional de IDs. Um ID sem prefixo pertence à aplicação declarante; `app:id` aponta para outra aplicação ou [fonte externa](external-sources.md#nome).
- O alvo deve declarar um ID explícito. IDs são únicos por aplicação.
- Alvos repetidos, inclusive equivalências com e sem prefixo, alvos inexistentes, autorreferências e ciclos causam erro.
- Todos os recursos carregados participam, inclusive os inalterados e os de validação. Uma violação bloqueia toda a aplicação.

```json title="manifests/review.json"
{
  "policy": "managed",
  "resources": [
    {
      "type": "custom_field",
      "id": "review_note",
      "spec": {
        "dt": "ToDo",
        "fieldname": "review_note",
        "fieldtype": "Small Text",
        "label": "Review Note"
      }
    },
    {
      "type": "property_setter",
      "id": "review_note_label",
      "depends_on": ["review_note"],
      "spec": {
        "doc_type": "ToDo",
        "field_name": "review_note",
        "property": "label",
        "value": "Internal Review"
      }
    }
  ]
}
```

O grafo completo é validado antes dos handlers lerem o estado dos recursos. Dependências têm precedência sobre a ordem dos handlers. Entre recursos disponíveis, o motor ordena por `order` do handler, tipo e posição da declaração.

Dependências garantem ordem de execução; não disponibilizam schema durante a validação inicial dos manifests. Os valores das specs permanecem literais.

## Dependências de schema

Um documento ou Singleton pode usar Custom Fields declarados em ancestrais diretos ou transitivos de `depends_on`. O DocType continua exigindo admissão. Por exemplo, admitir `ToDo` antes de usar este manifest:

```json title="manifests/schema.json"
{
  "policy": "managed",
  "resources": [
    {
      "id": "marker-field",
      "type": "custom_field",
      "spec": {"dt": "ToDo", "fieldname": "provisioning_marker", "fieldtype": "Data", "label": "Marker"}
    },
    {
      "type": "document",
      "depends_on": ["marker-field"],
      "spec": {
        "doctype": "ToDo",
        "identity": {"name": "provisioning-example"},
        "fields": {"description": "Example", "provisioning_marker": "configured"}
      }
    }
  ]
}
```

`plan()` projeta o schema em memória. Não insere Custom Fields, altera tabelas, modifica metadados em cache nem executa commit. Somente recursos de schema cuja política prevê criação ou atualização contribuem com efeitos; `default` preserva definições existentes. Declarações independentes e a ordem dos handlers não concedem visibilidade de schema. As mesmas regras valem para campos de tabela do pai e campos de dados filhos.

Property Setters planejados na ancestralidade de dependências afetam as verificações de metadados, incluindo campos somente de leitura e níveis de permissão. Permissões nativas de DocType e campo permanecem obrigatórias. Níveis de permissão projetados não autorizam a leitura de um campo existente atualmente inacessível; essa alteração de permissão exige aplicação separada. Property Setters persistidos e planejados mantêm a precedência nativa sobre atributos de Custom Field. O plano não simula controllers nem DDL; a validação nativa ainda pode rejeitar uma aplicação.

Identificadores de documentos e chaves de linhas filhas exigem campos existentes com o mesmo tipo de armazenamento. Alterar o tipo de armazenamento de um campo gerenciado existente ou trocar o DocType filho de uma tabela existente exige aplicação separada do schema. O planejador rejeita essas combinações antes das escritas.

Após um lote de schema, a aplicação relê os lotes restantes com metadados reais e valores armazenados antes de escrever. Isso considera valores padrão e normalização nativa. `Plan.changes` descreve a previsão original; `Plan.applied` lista as escritas realizadas, conforme a releitura; `Plan.unstable` as verifica. Quando as duas listas diferem, o relatório da aplicação lista as escritas aplicadas após o plano. Uma violação detectada nessa releitura interrompe os lotes restantes e identifica os recursos. Dois recursos que resolvem para o mesmo alvo após a releitura causam erro antes da escrita do lote.

Quando uma dependência é uma violação, um recurso dependente cuja leitura falha informa essa dependência junto com o erro. Um plano com violações não aplica nada.

DDL no MariaDB pode confirmar escritas anteriores além das alterações de schema. Uma falha posterior não desfaz esses commits. O chamador controla a transação e a recuperação; nem o modo biblioteca nem o app prometem atomicidade entre schema e dados.

Consultar [diagnóstico de execução](api.md#diagnostico-de-execucao) para etapas de falha, lotes incompletos e limites de rollback.

<div class="admonition tip" markdown>
<p class="admonition-title">Continue daqui</p>

Escolha um dos [tipos de recurso](resource-types.md) para preencher `spec` ou adapte um [manifest das receitas](recipes.md).

</div>

## JSON schemas offline

Manifests e seleções de exportação aceitam uma string `$schema` opcional para editores. É uma anotação: o motor nunca faz download nem validação remota. Consulte a [API de schemas](api.md#json-schemas-offline).

Manifests de Custom Field podem omitir `fieldtype` para usar defaults existentes e atualizações parciais; a seleção de exportação continua exigindo esse atributo para reconstrução portátil.
