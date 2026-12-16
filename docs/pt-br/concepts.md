# Conceitos

O manifest declara a configuração desejada. O plano compara essa declaração com o site; a aplicação executa as mudanças permitidas pela política.

<div class="grid fp-concepts" markdown>

<div class="card" markdown>

**Manifest**

Arquivo JSON do consumidor com declarações de recursos.

[Estrutura e políticas](manifest-format.md)

</div>

<div class="card" markdown>

**Recurso**

Uma configuração: campo, propriedade, documento ou Single.

[Escolher um tipo](resource-types.md)

</div>

<div class="card" markdown>

**Handler**

Implementação que valida, lê e escreve um tipo de recurso.

[Contrato dos handlers](architecture.md#handlers)

</div>

</div>

## Relações

### Do estado desejado ao plano

```mermaid
%%{init: {"flowchart": {"curve": "basis", "rankSpacing": 20, "nodeSpacing": 24, "padding": 10, "wrappingWidth": 96, "minNodeWidth": 64}, "themeVariables": {"fontFamily": "Inter, Arial, sans-serif", "fontSize": "16px"}}}%%
flowchart LR
    accTitle: Planejamento sem escritas
    accDescr: O manifest e o estado atual do site produzem um plano, sem gravar dados.
    inputs("Manifest + site"):::input --> plan("Plano"):::output
    classDef input stroke:#3b82f6,stroke-width:1.5px
    classDef process stroke-width:1.25px
    classDef output stroke:#10b981,stroke-width:1.5px
```

O plano identifica criações, atualizações, recursos inalterados e violações. **Divergência** é a diferença entre declaração e estado atual; a política decide o que fazer com ela.

### Da aplicação à verificação

```mermaid
%%{init: {"flowchart": {"curve": "basis", "rankSpacing": 20, "nodeSpacing": 24, "padding": 10, "wrappingWidth": 96, "minNodeWidth": 64}, "themeVariables": {"fontFamily": "Inter, Arial, sans-serif", "fontSize": "16px"}}}%%
flowchart LR
    accTitle: Aplicação e verificação
    accDescr: Apply recalcula o plano, executa escritas permitidas e verifica os recursos ao final.
    plan("Plano"):::input --> apply("Aplicar"):::process --> verify("Conferir"):::output
    classDef input stroke:#3b82f6,stroke-width:1.5px
    classDef process stroke-width:1.25px
    classDef output stroke:#10b981,stroke-width:1.5px
```

Antes de escrever, `apply()` recalcula o plano. Ao final, relê os recursos para verificar políticas e detectar instabilidade.

O consumidor declara manifests e handlers por hooks ou fontes explícitas. Um site também pode listar [fontes externas](external-sources.md): diretórios de manifests fora de qualquer app, como um repositório de configuração. O modo incorporado escolhe quando chamar a API; o adaptador Frappe lê apenas os consumidores instalados selecionados e as fontes configuradas.

<div class="admonition warning" markdown>
<p class="admonition-title">Escopo e transações</p>

Sem armazenamento explícito, `managed` atualiza registros correspondentes sem rastrear ownership. Com ownership habilitado, managed existente exige adoção antes de escritas. O estado de execução descreve progresso e o lote ativo, não a durabilidade da transação.

</div>

## Termos

| Termo                                       | Significado                                                                                                                                    |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Consumer app — aplicação consumidora        | Aplicação Frappe que declara manifests ou handlers por hooks ou configuração explícita.                                                        |
| Consumer — consumidor                       | Uma aplicação consumidora ou uma fonte externa: o namespace de IDs de recursos, origens e propriedade.                                         |
| External source — fonte externa             | Diretório de manifests fora de qualquer app instalado, descrito pelo próprio `provisioning.json` e identificado por um nome de fonte.          |
| Source descriptor — descritor de fonte      | O arquivo `provisioning.json` na raiz de uma fonte externa: nome, grupos, admissão e exigência de Git.                                         |
| Source group — grupo de fonte               | Diretório ou arquivo de uma fonte externa, lido recursivamente e ativo só quando seus apps exigidos estão instalados.                          |
| Source revision — revisão da fonte          | Commit Git, tags e estado de alterações não commitadas de uma fonte externa, registrados em relatórios e no histórico.                         |
| Manifest                                    | Arquivo que declara recursos, distribuído por uma aplicação consumidora.                                                                       |
| Resource — recurso                          | Unidade de configuração declarada em um manifest, como um campo personalizado ou documento.                                                    |
| Resource type — tipo de recurso             | Categoria de recurso. Cada tipo tem exatamente um handler.                                                                                     |
| Resource ID — ID do recurso                 | Identificador opcional da declaração, com escopo por aplicação, independente da chave do handler.                                              |
| Dependency — dependência                    | Pré-requisito explícito identificado pelo ID de um recurso.                                                                                    |
| Document identity — identidade do documento | Nome ou combinação de campos que localiza um documento, independente do ID da declaração.                                                      |
| Admission — admissão                        | Configuração explícita que permite um DocType no handler document; não concede permissões nativas.                                             |
| Single                                      | DocType com um documento lógico identificado pelo nome do DocType, inclusive antes de persistir valores.                                       |
| Child table — tabela filha                  | Campo do pai com documentos filhos gravados pelo ciclo de vida do ORM do pai.                                                                  |
| Row key — chave da linha                    | Um ou vários campos comuns do filho que identificam a linha dentro da tabela e do pai.                                                         |
| Table strategy — estratégia da tabela       | Semântica explícita replace, merge ou append, independente da política do recurso.                                                             |
| Key — chave                                 | Texto que identifica um recurso entre os recursos do mesmo tipo, construído pelo handler a partir da spec.                                     |
| Spec                                        | Atributos do recurso declarados no manifest.                                                                                                   |
| Source — origem                             | Local da declaração: consumidor, caminho do manifest e posição (`app:path#index`).                                                             |
| Handler                                     | Código que lê, cria, atualiza e exclui recursos de um tipo.                                                                                    |
| Policy — política                           | Regra que determina a ação do handler quando o recurso já existe no site.                                                                      |
| Comparison — comparação                     | Regras de igualdade definidas pelo handler que produzem diferenças entre campos declarados e atuais.                                           |
| Missing — ausente                           | Campo ausente, distinto de null explícito na comparação estruturada.                                                                           |
| Change — alteração                          | Ação e diferenças que um plano apresenta para um recurso.                                                                                      |
| Action — ação                               | `create`, `update`, `unchanged` ou `violation`.                                                                                                |
| Violation — violação                        | Recurso cuja política permite somente verificar e que não corresponde ao site.                                                                 |
| Unstable — instável                         | Recurso managed que difere após a aplicação, inclusive se inicialmente inalterado, ou recurso criado pela aplicação que difere ou desapareceu. |
| Applied — aplicado                          | Escrita de um lote de execução concluído, independente do estado do commit.                                                                    |
| Planning effect — efeito de planejamento    | Descrição, feita por um handler, de uma escrita de schema planejada, visível aos recursos dependentes durante o planejamento.                  |
| Plan — plano                                | Lista de alterações necessárias para o site corresponder aos manifests. Seu cálculo não altera dados.                                          |
| Apply — aplicação                           | Execução de um plano no site.                                                                                                                  |
| Ownership — propriedade                     | Registro de que um recurso é gerenciado pelo Frappe Provisioning e de seu consumidor.                                                          |
| Drift — divergência                         | Diferença entre um manifest e o site.                                                                                                          |

No código, utilize os termos em inglês, sem sinônimos. Adicione termos à fonte em inglês antes de utilizá-los no código.

## Ownership cooperativo

As verificações se aplicam a chamadas que usam o mesmo armazenamento habilitado. Formulários nativos, escritores externos e `store=None` explícito mantêm comportamento nativo ou legado. Ownership complementa permissões nativas; não é uma fronteira de controle de acesso.
