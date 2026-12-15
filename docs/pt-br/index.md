# Frappe Provisioning

Provisionamento declarativo de configurações para aplicações Frappe. Um pacote Python oferece uma biblioteca e um app Frappe opcional para coordenação.

Esta tradução é mantida manualmente. O [inglês é a fonte principal](https://dev-assessoria-tech.github.io/frappe-provisioning/).

Comece pelo [início rápido](quick-start.md), explore [receitas](recipes.md), investigue falhas com [diagnóstico](troubleshooting.md) ou automatize um consumidor com [integração CI/CD](ci-cd-integration.md).

## Instalação

Escolha quem coordena o provisionamento. Os dois modos usam os mesmos manifests, políticas e handlers nativos.

### App coordenador

```bash
bench get-app --branch v0.3.0 https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

Consumidores apenas declaram hooks. Os comandos do app coletam declarações de todos os consumidores instalados.

### Biblioteca incorporada

Declare o pacote nas dependências Python do consumidor; o Bench instala no ambiente Python compartilhado. Uma dependência Git funciona sem publicação no PyPI:

```toml
[project]
dependencies = [
    "frappe_provisioning @ git+https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning.git@v0.3.0",
]
```

Use uma tag ou commit compatível fixado em deploys. As releases também fornecem wheels. A [automação de releases](automation.md#distribuicao-no-pypi) descreve a publicação opcional no PyPI. Enquanto a versão escolhida não estiver publicada lá, instale pelo Git ou wheel da release.

Não adicione `frappe_provisioning` a `required_apps` nem execute `install-app` para uso incorporado. Handlers nativos exigem [ambiente Frappe compatível](compatibility.md). Todos os consumidores de um Bench compartilham a versão do pacote Python e precisam declarar dependências compatíveis.

## Uso

No `hooks.py` do consumidor:

```python
provisioning_manifests = ["manifests"]
provisioning_document_doctypes = ["ToDo"]
```

A admissão é necessária apenas para recursos document e singleton e não concede permissões nativas. Adicione arquivos JSON conforme o [formato dos manifests](manifest-format.md).

### Comandos do app coordenador

```bash
bench --site <site> provisioning plan
bench --site <site> provisioning apply
```

O planejamento não escreve. O comando de aplicação confirma a transação em caso de sucesso e desfaz em caso de erro, respeitando os [limites de schema no MariaDB](architecture.md#regras).

### Acionamento incorporado

Dentro do contexto do site Frappe inicializado e conectado pelo consumidor:

```python
from frappe_provisioning.api import Provisioner

provisioner = Provisioner.from_apps("consumer_app")
plan = provisioner.plan()
result = provisioner.apply()
```

O consumidor escolhe quando chamar e quando confirmar ou desfazer a transação. A biblioteca não gerencia conexões ou transações do site. Instalação e migração não aplicam provisionamento automaticamente.

Escolha um coordenador para cada conjunto de recursos. Consumidores selecionados não incluem outros apps implicitamente; dependências fora da seleção falham. A [API Python](api.md) descreve fontes, handlers e admissão explícitos.

## Referências

- [Conceitos](concepts.md)
- [Tipos de recurso](resource-types.md)
- [Desenvolvimento e testes](development.md)
- [Automação](automation.md)
- [Roadmap](roadmap.md)
