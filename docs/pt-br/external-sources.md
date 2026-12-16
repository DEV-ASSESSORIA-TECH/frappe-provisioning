# Fontes externas

Uma fonte externa é um diretório de manifests que não pertence a nenhum app instalado, como o checkout de um repositório de configuração. O app coordenador a lê da configuração do site; integrações embutidas a carregam explicitamente. Ela usa o mesmo formato de manifest, handlers, políticas, posse e histórico de um app.

<div class="admonition tip" markdown>
<p class="admonition-title">Quando usar</p>

Use um hook de app quando a configuração acompanha o código que precisa dela. Use uma fonte externa quando a configuração pertence a um ambiente: um site, ou um grupo de sites, com revisão e ciclo de publicação próprios.

</div>

## Declare a fonte no site

Liste cada fonte no `site_config.json` com um caminho absoluto:

```json title="sites/<site>/site_config.json"
{
	"provisioning_sources": [
		{"path": "/srv/provisioning/base"},
		{"path": "/srv/provisioning/production"}
	]
}
```

Ou com o Bench:

```bash
bench --site <site> set-config -p provisioning_sources '[{"path": "/srv/provisioning/production"}]'
```

- Cada item é um objeto apenas com `path`. O caminho precisa ser absoluto e apontar para um diretório existente.
- As fontes são lidas depois de todos os apps instalados, na ordem da lista.
- Uma lista em `common_site_config.json` vale para todos os sites do Bench que não definem a sua.
- Só administradores do servidor editam a configuração do site; ela é a fronteira de confiança das fontes externas.

## Descreva a fonte

Cada fonte tem um descritor `provisioning.json` na raiz:

```json title="/srv/provisioning/production/provisioning.json"
{
	"$schema": "https://raw.githubusercontent.com/DEV-ASSESSORIA-TECH/frappe-provisioning/v0.6.0/frappe_provisioning/schemas/source-v1.schema.json",
	"format_version": 1,
	"name": "production",
	"groups": [
		{"path": "core"},
		{"path": "consumer_app", "requires_apps": ["consumer_app"]},
		{"path": "optional_app", "requires_apps": ["optional_app"], "when_missing": "skip"}
	],
	"document_doctypes": ["ToDo", "Note"],
	"require_clean_git": true
}
```

| Atributo            | Obrigatório | Significado                                                                                                  |
| ------------------- | ----------- | ------------------------------------------------------------------------------------------------------------ |
| `format_version`    | sim         | Sempre `1`.                                                                                                  |
| `name`              | sim         | Nome de consumidor da fonte: letras minúsculas, dígitos e `_`, começando com letra.                          |
| `groups`            | sim         | Lista não vazia de diretórios ou arquivos a ler, em ordem.                                                   |
| `document_doctypes` | não         | DocTypes admitidos para recursos `document` e `singleton`, como faz o hook `provisioning_document_doctypes`. |
| `require_clean_git` | não         | Com `true`, plan e apply falham se a fonte não for um checkout Git commitado e sem alterações pendentes.     |
| `$schema`           | não         | Validação no editor; ignorado em execução.                                                                   |

Atributos desconhecidos são erros, e todos os erros do descritor são relatados de uma vez.

### Nome

O nome faz o papel de nome de app. Ele aparece na origem das declarações (`production:core/todo.json#0`), nas dependências (`production:todo-priority`), como dono dos recursos e no histórico.

Ele não pode ser o nome de um app instalado, de um app presente no Bench, `frappe` ou `frappe_provisioning`, e duas fontes configuradas não podem compartilhá-lo. Isso impede que um diretório assuma recursos de um app instalado depois. Mudar o nome de uma fonte muda o dono dos seus recursos: adote-os de novo com o novo nome.

### Grupos

| Atributo        | Obrigatório | Significado                                                                     |
| --------------- | ----------- | ------------------------------------------------------------------------------- |
| `path`          | sim         | Diretório ou arquivo abaixo da raiz da fonte, com separadores `/`.              |
| `requires_apps` | não         | Apps que precisam estar instalados no site para o grupo ser lido.               |
| `when_missing`  | não         | `error` (padrão) ou `skip`, quando falta um app exigido. Exige `requires_apps`. |

- Um grupo de diretório lê todos os arquivos `*.json` abaixo dele, incluindo subdiretórios, ordenados pelo caminho relativo.
- Entradas cujo nome começa com ponto (`.git`, `.github`, `.draft.json`) não são lidas. Links simbólicos para diretórios não são seguidos; arquivos linkados precisam ficar dentro da fonte.
- O caminho de um grupo não pode ser a raiz, o descritor, uma entrada oculta ou algo fora da fonte. Grupos não podem se sobrepor: cada arquivo pertence a um grupo.
- Um grupo ativo sem nenhum manifest é erro, o que pega caminhos digitados errado.
- Um grupo pulado é relatado e nunca lido: um app ausente com `when_missing: "skip"` não torna seus arquivos válidos.

A ordem de grupos e arquivos nunca substitui dependências: declare `depends_on` quando um recurso precisa de outro.

## Organize um repositório de configuração

Um repositório por ambiente mantém revisão, publicação e retorno independentes:

```text
provisioning-production/
├── provisioning.json
├── core/
│   ├── roles/
│   │   └── reviewer.json
│   └── todo/
│       └── todo.json
├── consumer_app/
│   ├── note/
│   │   └── note.json
│   └── settings/
│       └── consumer-settings.json
└── optional_app/
    └── todo/
        └── todo-review.json
```

Convenções:

- **Um grupo por app alvo.** Dê ao diretório o nome do app cujos DocTypes ele altera e declare `requires_apps`. Recursos em DocTypes do próprio Frappe ficam em `core`, sem requisitos.
- **Subdiretórios por DocType ou módulo.** Use nomes minúsculos com hífens. Mantenha juntos os manifests de um DocType: `todo/todo.json`, `note/note.json`.
- **Manifests pequenos e temáticos.** Um assunto por arquivo é mais fácil de revisar que um arquivo por ambiente.
- **IDs estáveis.** Dê a cada recurso um `id` com o nome do seu alvo, como `todo-priority` ou `role-reviewer`. IDs valem dentro da fonte, então dependências ficam `production:role-reviewer`.
- **`$schema` em cada manifest e no descritor**, fixado na versão em uso, para validação no editor.
- **Sem segredos.** Manifests são arquivos comuns num repositório; mantenha credenciais na configuração do site.

### Base compartilhada e fontes de ambiente

Vários ambientes costumam compartilhar quase toda a configuração. Declare duas fontes em cada site: uma compartilhada e uma do ambiente.

```json title="sites/<site>/site_config.json"
{
	"provisioning_sources": [
		{"path": "/srv/provisioning/base"},
		{"path": "/srv/provisioning/production"}
	]
}
```

```json title="/srv/provisioning/production/core/todo/todo.json"
{
	"policy": "managed",
	"resources": [
		{
			"type": "property_setter",
			"id": "todo-priority-default",
			"depends_on": ["base:todo-priority"],
			"spec": {"doc_type": "ToDo", "field_name": "priority", "property": "default", "value": "High"}
		}
	]
}
```

A fonte do ambiente acrescenta declarações e pode depender da base. Ela não pode sobrescrever uma declaração da base: declarar o mesmo recurso duas vezes falha como duplicado. Sobrescritas por ambiente estão previstas em [perfis de provisionamento](roadmap.md#motor).

## Revisões Git

Quando uma fonte está dentro de uma work tree Git, cada plan e apply registra:

- o commit de `HEAD`,
- as tags que apontam para ele,
- se arquivos abaixo do diretório da fonte têm alterações não commitadas.

O Provisioning executa apenas o comando `git` local, somente leitura e sem rede, hooks ou monitores de arquivos; variáveis `GIT_*` herdadas são ignoradas. Alterações fora do diretório da fonte, no mesmo repositório, não contam.

O relatório em texto começa com uma linha por fonte:

```text
Source production: /srv/provisioning/production at 3f2c1a9b7d4e (v2026.12.1)
    skipped optional_app: missing optional_app
```

Relatórios JSON trazem os mesmos dados em `sources`, e o histórico os guarda no resultado de cada apply:

```json
"sources": [
	{
		"name": "production",
		"kind": "path",
		"root": "/srv/provisioning/production",
		"require_clean_git": true,
		"groups": [
			{"path": "core", "status": "active"},
			{"path": "optional_app", "status": "skipped", "requires_apps": ["optional_app"], "missing_apps": ["optional_app"]}
		],
		"revision": {"vcs": "git", "commit": "3f2c1a9b7d4e…", "tags": ["v2026.12.1"], "dirty": false}
	}
]
```

Quando a revisão não pode ser lida, `revision` é `{"vcs": null, "reason": ...}` com um de `git_unavailable`, `not_a_repository`, `untrusted_repository` (o Git recusa um diretório de outro usuário) ou `git_failed`.

Com `require_clean_git`, plan, apply e adoção falham quando a fonte não tem revisão legível, não tem commit ou tem alterações não commitadas. O descritor, os manifests ativos e os destinos de seus links simbólicos precisam estar versionados no Git, inclusive arquivos cobertos por regras de exclusão. Arquivos ignorados fora da configuração consumida não bloqueiam a execução. Ative em produção para que cada apply corresponda a um commit revisado.

### Publique uma configuração

1. Revise as mudanças num pull request do repositório de configuração.
1. Crie uma tag no commit revisado, por exemplo `v2026.12.1`.
1. No servidor, faça checkout da tag: `git -C /srv/provisioning/production fetch --tags && git -C /srv/provisioning/production checkout v2026.12.1`.
1. Rode `bench --site <site> provisioning plan` e depois `apply`.
1. Para voltar, faça checkout da tag anterior e aplique de novo. O Provisioning nunca apaga recursos: remover uma declaração não remove o que ela criou.

O Provisioning não faz fetch, checkout nem autenticação. Buscar fontes de um repositório remoto está no [roadmap](roadmap.md#fontes-externas).

## Inspecione as fontes

```bash
bench --site <site> provisioning sources
```

```text
Source production: /srv/provisioning/production at 3f2c1a9b7d4e (v2026.12.1)
    core: 4 manifest(s)
    consumer_app: 2 manifest(s)
    optional_app: skipped, missing optional_app
```

O comando valida a configuração e os descritores, conta manifests e lê revisões, sem ler o conteúdo dos manifests nem gravar nada. Ele sai com status 1 quando uma fonte é inválida ou não atende `require_clean_git`. `--format json` imprime um documento descrito por `get_schema("sources")`.

## Use fontes nos comandos

Tudo que aceita nomes de apps aceita nomes de fontes:

```bash
bench --site <site> provisioning plan
bench --site <site> provisioning adopt --pending --app production
bench --site <site> provisioning history list --app production
```

- `plan` e `apply` leem todos os apps instalados e depois todas as fontes configuradas.
- `Provisioner.from_apps("production")` seleciona só essa fonte; dependências fora da seleção falham, como para apps. Os caminhos configurados, o JSON dos descritores e os nomes de todas as fontes continuam sendo verificados para evitar conflitos de identidade. Caminhos de grupos, requisitos de apps e manifests são validados apenas nas fontes selecionadas; erros em grupos não selecionados não bloqueiam a seleção.
- `document_doctypes` entra na admissão da execução, como o hook de cada app.
- Fontes contêm apenas JSON. Os tipos de recurso vêm dos handlers nativos e do `provisioning_handlers` dos apps instalados.

## Uso embutido

Sem o app coordenador, carregue uma fonte explicitamente:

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
plan = provisioner.plan()
```

`Provisioner(sources=...)` lê cada fonte depois dos `manifests` explícitos; um nome de fonte igual ao app de um manifest falha. A admissão continua explícita: passe `source.document_doctypes` aos handlers só se você os aceitar. `provisioner.describe_sources()` devolve as descrições com as revisões atuais.

## Valide um repositório de configuração no CI

O descritor e os manifests têm schemas offline: `source-v1.schema.json` e `manifest-v1.schema.json`, publicados no pacote e no repositório. Qualquer validador Draft 2020-12 os verifica sem site, por exemplo:

```bash
check-jsonschema --schemafile source-v1.schema.json provisioning.json
check-jsonschema --schemafile manifest-v1.schema.json $(find . -name '*.json' -not -name provisioning.json -not -path './.*')
```

Schemas verificam estrutura. Caminhos de grupos, apps instalados, DocTypes, dependências e permissões são verificados por `bench provisioning sources` e `plan` num site.
