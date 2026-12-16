# Integração CI/CD

Este guia automatiza o provisionamento na **esteira de entrega de um consumidor**.

<div class="admonition note" markdown>
<p class="admonition-title">Objetivo da verificação</p>

Depois de aplicar, comprovar que o plano não tem escritas nem violações restantes. Um `plan` com saída 0, sozinho, não comprova convergência.

</div>

## Valide em site descartável

Use Bench/site isolados com Frappe compatível, banco e Redis. Instale o consumidor e suas dependências. Para o CLI, registre e instale também o app Provisioning. O [workflow de integração](https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning/blob/main/.github/workflows/ci.yml) contém um bootstrap completo do Bench.

Adicione esta etapa depois que sua esteira Frappe criar esse ambiente. Substitua caminho do Bench, site e pacote consumidor pelos valores de suas fixtures:

```yaml title=".github/workflows/consumer-ci.yml"
- name: Verify provisioning on a disposable site
  working-directory: /home/runner/frappe-bench
  env:
    SITE: provisioning-ci.localhost
  shell: bash
  run: |
    set -euo pipefail
    bench --site "$SITE" provisioning plan
    bench --site "$SITE" provisioning apply
    bench --site "$SITE" execute consumer_app.provisioning_ci.assert_converged
```

O CLI reúne todos os consumidores instalados. Mantenha somente as fixtures pretendidas nesse site. Coloque esta verificação sem escritas em `provisioning_ci.py` do consumidor:

```python title="consumer_app/provisioning_ci.py"
from frappe_provisioning.api import Provisioner
from frappe_provisioning.engine.resource import ProvisioningError


def assert_converged():
    plan = Provisioner.from_apps("consumer_app").plan()
    if plan.violations or plan.writes:
        raise ProvisioningError("Provisioning is not converged")
```

`plan` retorna 0 quando propõe escritas managed sem violações; seu sucesso isolado não comprova idempotência. A verificação explícita após apply garante ausência de escritas restantes. O próprio apply retorna 1 na instabilidade final, embora confirme a transação aberta nesse caso.

Jobs de PR usam runners hospedados descartáveis ou isolamento equivalente, sem credenciais de deploy. Não execute código não confiável de PR contra Bench operacional ou runner de deploy privilegiado.

## Consumidores somente incorporados

O app coordenador é dispensável quando o consumidor controla o acionamento. Em `consumer_app/provisioning_ci.py`, este wrapper controla sua transação explicitamente:

```python title="consumer_app/provisioning_ci.py"
import frappe

from frappe_provisioning.api import Provisioner, execution_lock
from frappe_provisioning.engine.resource import ProvisioningError


def apply_and_check():
    with execution_lock():
        try:
            provisioner = Provisioner.from_apps("consumer_app")
            result = provisioner.apply()
            if result.unstable:
                raise ProvisioningError("Provisioning is unstable")
            final_plan = provisioner.plan()
            if final_plan.violations or final_plan.writes:
                raise ProvisioningError("Provisioning is not converged")
            frappe.db.commit()
        except BaseException:
            frappe.db.rollback()
            raise
```

Chame com `bench --site "$SITE" execute consumer_app.provisioning_ci.apply_and_check` em vez da etapa CLI. O Bench fornece contexto conectado; o consumidor fornece commit/rollback. Este wrapper trata instabilidade como falha e solicita rollback, diferentemente do comportamento do CLI. Commits de DDL do MariaDB continuam irreversíveis por esse rollback nos dois modos.

## Aplique em um deploy controlado

Use job de deploy separado para commit/tag revisado, com ambiente aprovado e credenciais indisponíveis às PRs. Instale essa versão exata do consumidor e dependências compatíveis, execute as migrações nativas necessárias e acione um coordenador:

```bash title="Deployment job"
set -euo pipefail
bench --site "$SITE" provisioning plan
bench --site "$SITE" provisioning apply
bench --site "$SITE" execute consumer_app.provisioning_ci.assert_converged
```

Preserve `plan` como log revisável; não interprete sua saída humana como API estável. Apply recalcula seu plano; a prévia anterior não reserva recursos nem garante escritas idênticas. Remova valores sensíveis antes de armazenar logs ou artefatos.

Serialize deploys cooperantes do mesmo site. Um grupo de concorrência do workflow só coordena aquele workflow; não bloqueia usuários do CLI, outros repositórios ou processos. O apply do CLI usa um lock consultivo do MariaDB para o banco conectado; consumidores incorporados devem entrar no [bloqueio explícito](api.md#bloqueio-de-execucao) antes da descoberta e mantê-lo até commit/rollback. Ele coordena chamadas cooperantes do Provisioning, não escritas externas.

Uma falha interrompe o deploy e preserva diagnósticos, sem tentativas cegas. DDL pode confirmar trabalho anterior; avalie a execução parcial antes de repetir. Consulte [diagnóstico](troubleshooting.md#aplicacao-falha-apos-alterar-schema).

## Fixe a dependência da biblioteca

Use tag, commit ou wheel verificado conforme a [instalação](index.md#biblioteca-incorporada). Use uma versão exata do PyPI somente depois que ela estiver publicada. Instalar o pacote não instala o Frappe nem aplica manifests automaticamente.

## Relatórios legíveis por máquina

```bash
bench --site "$SITE" provisioning plan --format json > plan.json
bench --site "$SITE" provisioning apply --format json > apply.json
```

Guarde relatórios como artefatos revisados do deployment. Valores ficam excluídos sem solicitação explícita.
