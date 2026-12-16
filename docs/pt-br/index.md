<div class="fp-hero">
<svg xmlns="http://www.w3.org/2000/svg" width="880" height="200" viewBox="0 0 880 200" role="img" aria-labelledby="title desc">
  <title id="title">Frappe Provisioning</title>
  <desc id="desc">Two diverging states align in a continuous blue-to-green transition. Configuration as Code for Frappe.</desc>
  <defs>
    <linearGradient id="state" x1="0" x2="1"><stop offset=".36" stop-color="#3B82F6"/><stop offset=".83" stop-color="#10B981"/></linearGradient>
    <style>
      .name { fill: #172033; }
      .tagline { fill: #526176; }
      @media (prefers-color-scheme: dark) { .name { fill: #F1F5F9; } .tagline { fill: #94A3B8; } }
    </style>
  </defs>
  <g transform="translate(20 20) scale(1.25)" fill="none">
    <path d="M16 24H40L74 48H112 M16 104H40L74 80H112" stroke="url(#state)" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"/>
  </g>
  <g font-family="Inter, Arial, sans-serif">
    <text class="name" x="218" y="97" font-size="54" font-weight="700" letter-spacing="-1.8">Frappe Provisioning</text>
    <text class="tagline" x="220" y="140" font-size="24" font-weight="400">Configuration as Code for Frappe.</text>
  </g>
</svg>
</div>

# Declare. Confira. Aplique.

Configurações Frappe em JSON, com prévia das mudanças, aplicação pelas APIs nativas e detecção de desvios.

## Instalação

Escolha quem coordena o provisionamento. Os dois modos usam os mesmos manifests, políticas e handlers nativos.

<div class="grid fp-paths" markdown>

<div class="card" markdown>

**App coordenador**

Use os comandos Bench para reunir os manifests dos consumidores instalados.

[Instalar e usar o app nesta página](#app-coordenador)

</div>

<div class="card" markdown>

**Biblioteca incorporada**

Chame a API no seu app e escolha o escopo, o momento de execução e a transação.

[Incorporar a biblioteca nesta página](#biblioteca-incorporada)

</div>

</div>

Precisa de um exemplo completo? O [início rápido](quick-start.md) percorre manifest, planejamento, aplicação e verificação.

### App coordenador

```bash
bench get-app --branch v0.6.0 https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

Consumidores apenas declaram hooks. Os comandos do app coletam declarações de todos os consumidores instalados e das [fontes externas](external-sources.md) listadas na configuração do site.

### Biblioteca incorporada

Declare o pacote nas dependências Python do consumidor; o Bench instala no ambiente Python compartilhado. Uma dependência Git funciona sem publicação no PyPI:

```toml
[project]
dependencies = [
    "frappe_provisioning @ git+https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning.git@v0.6.0",
]
```

Use uma tag ou commit compatível fixado em deploys. As releases também fornecem wheels. Enquanto a versão escolhida não estiver publicada lá, instale pelo Git ou wheel da release.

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

O consumidor escolhe quando chamar e quando confirmar ou desfazer a transação. A biblioteca não gerencia a conexão do consumidor nem sua transação de recursos; um backend de estado explicitamente habilitado controla transações separadas de estado. Instalação e migração não aplicam provisionamento automaticamente.

Escolha um coordenador para cada conjunto de recursos. Consumidores selecionados não incluem outros apps implicitamente; dependências fora da seleção falham. A [API Python](api.md) descreve fontes, handlers e admissão explícitos.

## Explore os guias

<div class="grid" markdown>

<div class="card" markdown>

**Receitas**

Exemplos de campos, propriedades, documentos e tabelas filhas.

[Ver manifests práticos](recipes.md)

</div>

<div class="card" markdown>

**Diagnóstico**

Permissões, dependências, divergências e falhas parciais.

[Investigar um problema](troubleshooting.md)

</div>

<div class="card" markdown>

**Integração CI/CD**

Automatize plan e apply na esteira do seu app consumidor.

[Integrar à sua esteira](ci-cd-integration.md)

</div>

<div class="card" markdown>

**API Python**

Seleção de consumidores, fontes explícitas e controle de execução.

[Consultar a API](api.md)

</div>

<div class="card" markdown>

**Fontes externas**

Manifests de um repositório de configuração, organizados por ambiente e app.

[Organizar um repositório de configuração](external-sources.md)

</div>

</div>

## Referências

[Conceitos](concepts.md) · [Tipos de recurso](resource-types.md) · [Compatibilidade](compatibility.md) · [Roadmap](roadmap.md)
