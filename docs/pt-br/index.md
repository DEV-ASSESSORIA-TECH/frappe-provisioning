# Frappe Provisioning

Provisionamento declarativo de configurações para aplicações Frappe.

Aplicações consumidoras declaram manifests JSON por hooks. O motor compara essas declarações com o site, apresenta um plano e aplica as alterações por handlers registrados.

Esta versão é mantida manualmente. O [inglês é a fonte principal](https://dev-assessoria-tech.github.io/frappe-provisioning/).

- [Formato dos manifests e políticas](manifest-format.md)
- [Tipos de recurso incluídos](resource-types.md)
- [Compatibilidade](compatibility.md)
- [Desenvolvimento e testes](development.md)
- [Automação e releases](automation.md)
- [Estado das funcionalidades](roadmap.md)

## Instalação

```bash
bench get-app https://github.com/DEV-ASSESSORIA-TECH/frappe-provisioning
bench --site <site> install-app frappe_provisioning
```

## Uso

No `hooks.py` da aplicação consumidora:

```python
provisioning_manifests = ["manifests"]
```

Para o site:

```bash
bench --site <site> provisioning plan
bench --site <site> provisioning apply
```

O planejamento não grava dados. A aplicação confirma a transação em caso de sucesso; alterações de schema no MariaDB têm [limites de transação](architecture.md#regras).
