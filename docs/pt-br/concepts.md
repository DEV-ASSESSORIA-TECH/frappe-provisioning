# Conceitos

Termos usados no código, nos testes e na documentação. No código, utilizar os termos em inglês, sem sinônimos. Adicionar o termo à fonte em inglês antes de utilizá-lo no código.

## Termos

| Termo | Significado |
|---|---|
| Consumer app — aplicação consumidora | Aplicação Frappe que declara manifests ou handlers por hooks. |
| Manifest | Arquivo que declara recursos, distribuído por uma aplicação consumidora. |
| Resource — recurso | Unidade de configuração declarada em um manifest, como um campo personalizado ou documento. |
| Resource type — tipo de recurso | Categoria de recurso. Cada tipo tem exatamente um handler. |
| Resource ID — ID do recurso | Identificador opcional da declaração, com escopo por aplicação, independente da chave do handler. |
| Dependency — dependência | Pré-requisito explícito identificado pelo ID de um recurso. |
| Key — chave | Texto que identifica um recurso entre os recursos do mesmo tipo, construído pelo handler a partir da spec. |
| Spec | Atributos do recurso declarados no manifest. |
| Source — origem | Local da declaração: aplicação, caminho do manifest e posição (`app:path#index`). |
| Handler | Código que lê, cria, atualiza e exclui recursos de um tipo. |
| Policy — política | Regra que determina a ação do handler quando o recurso já existe no site. |
| Comparison — comparação | Regras de igualdade definidas pelo handler que produzem diferenças entre campos declarados e atuais. |
| Missing — ausente | Campo ausente, distinto de null explícito na comparação estruturada. |
| Change — alteração | Ação e diferenças que um plano apresenta para um recurso. |
| Action — ação | `create`, `update`, `unchanged` ou `violation`. |
| Violation — violação | Recurso cuja política permite somente verificar e que não corresponde ao site. |
| Unstable — instável | Recurso gravado que ainda difere do manifest porque o site alterou um valor declarado ao salvar. |
| Plan — plano | Lista de alterações necessárias para o site corresponder aos manifests. Seu cálculo não altera dados. |
| Apply — aplicação | Execução de um plano no site. |
| Ownership — propriedade | Registro de que um recurso é gerenciado pelo Frappe Provisioning e de sua aplicação consumidora. |
| Drift — divergência | Diferença entre um manifest e o site. |

## Relações

Os identificadores do diagrama mantêm a terminologia utilizada no código.

```
Consumer app ──hooks──▶ Manifests ──contain──▶ Resources (type + policy + optional ID/dependencies)
             └─hooks──▶ Handlers ──one per──▶ Resource type

Manifests + site ──▶ Plan ──▶ Apply ──▶ site changes
Manifests + site ──▶ Drift
```

- A aplicação consumidora não chama o motor; apenas declara manifests e handlers.
- O motor lê as declarações das aplicações instaladas, sem conhecer uma aplicação consumidora específica.
- A política `managed` atualiza recursos existentes correspondentes sem rastrear propriedade.
