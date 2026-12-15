# Conceitos

Termos usados no código, nos testes e na documentação. No código, utilizar os termos em inglês, sem sinônimos. Adicionar o termo à fonte em inglês antes de utilizá-lo no código.

## Termos

| Termo                                       | Significado                                                                                                                                    |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Consumer app — aplicação consumidora        | Aplicação Frappe que declara manifests ou handlers por hooks ou configuração explícita.                                                        |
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
| Source — origem                             | Local da declaração: aplicação, caminho do manifest e posição (`app:path#index`).                                                              |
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
| Ownership — propriedade                     | Registro de que um recurso é gerenciado pelo Frappe Provisioning e de sua aplicação consumidora.                                               |
| Drift — divergência                         | Diferença entre um manifest e o site.                                                                                                          |

## Relações

Os identificadores do diagrama mantêm a terminologia utilizada no código.

```mermaid
flowchart TD
    accTitle: Resource declarations
    accDescr: Consumer apps declare manifests and handlers through hooks. Manifests contain resources and each resource type has one handler.
    app["Consumer app"] -->|configuração| manifests["Manifests"]
    app -->|configuração| handlers["Handlers"]
    manifests -->|contain| resources["Resources<br/>type + policy + optional ID/dependencies"]
    handlers -->|one per| types["Resource type"]
```

```mermaid
flowchart TD
    accTitle: Planning and applying
    accDescr: Manifests and site state are compared to produce a plan and identify drift. Applying the plan changes the site.
    inputs["Manifests + site"] --> plan["Plan"]
    inputs --> drift["Drift"]
    plan --> apply["Apply"]
    apply --> changes["Site changes"]
```

- A aplicação consumidora declara manifests e handlers; integrações incorporadas escolhem quando chamar a API pública.
- O motor recebe fontes e handlers explícitos; o adaptador Frappe lê consumidores instalados selecionados.
- A política `managed` atualiza recursos existentes correspondentes sem rastrear propriedade.

O estado da execução registra progresso observado e o lote ativo; não estabelece a durabilidade da transação.
