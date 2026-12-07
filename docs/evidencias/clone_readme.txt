=== Clone limpo do README — 2026-12-06T03:09:20-0300 ===
Cloning into '/var/folders/jx/w82646_s5t774mpx814v893w0000gn/T/tmp.9na3przGUb/repo'...
done.
HEAD f1454e1 em /var/folders/jx/w82646_s5t774mpx814v893w0000gn/T/tmp.9na3przGUb/repo

[1] Arquivos citados para subir o projeto e o painel estático
  ok  README.md
  ok  docker-compose.yml
  ok  Makefile
  ok  mkdocs.yml
  ok  docs/painel/index.html
  ok  scripts/exportar_metricas.py
  ok  data/geo/br_uf.geojson
  ok  dbt/dbt_project.yml
   ✓ clone contém o README, o compose, o dbt e o painel estático

[2] docker compose config
db
carga
dashboard
   ✓ o compose do clone é válido

[3] docker compose up -d db dashboard
Banco do clone na porta 5435, container farmadata_clone_db.
A porta 5432 e o farmadata_db desta máquina não entram nesse comando.
O serviço carga não sobe: o README usa ele para baixar o SNGPC do ano.
 Network farmadata_clone_default  Creating
 Network farmadata_clone_default  Created
 Volume farmadata_clone_pip_cache  Creating
 Volume farmadata_clone_pip_cache  Created
 Volume farmadata_clone_pgdata  Creating
 Volume farmadata_clone_pgdata  Created
 Container farmadata_clone_db  Creating
 Container farmadata_clone_dashboard  Creating
 Container farmadata_clone_dashboard  Created
 Container farmadata_clone_db  Created
 Container farmadata_clone_db  Starting
 Container farmadata_clone_dashboard  Starting
 Container farmadata_clone_dashboard  Started
 Container farmadata_clone_db  Started
NAME                        IMAGE                COMMAND                  SERVICE     CREATED         STATUS                            PORTS
farmadata_clone_dashboard   python:3.12-slim     "sh -c 'pip install …"   dashboard   6 seconds ago   Up 5 seconds                      0.0.0.0:8501->8501/tcp, [::]:8501->8501/tcp
farmadata_clone_db          postgres:16-alpine   "docker-entrypoint.s…"   db          6 seconds ago   Up 5 seconds (health: starting)   0.0.0.0:5435->5432/tcp, [::]:5435->5432/tcp
 tabelas_public 
----------------
             26
(1 row)

   ✓ o clone subiu o PostgreSQL e o schema inicial
   containers do clone removidos ao final do teste

=== RESULTADO: clone com o README, compose válido e docker compose up do banco ✓ ===
 Container farmadata_clone_dashboard  Stopping
 Container farmadata_clone_db  Stopping
 Container farmadata_clone_db  Stopped
 Container farmadata_clone_db  Removing
 Container farmadata_clone_db  Removed
 Container farmadata_clone_dashboard  Stopped
 Container farmadata_clone_dashboard  Removing
 Container farmadata_clone_dashboard  Removed
 Volume farmadata_clone_pgdata  Removing
 Network farmadata_clone_default  Removing
 Volume farmadata_clone_pip_cache  Removing
 Volume farmadata_clone_pgdata  Removed
 Volume farmadata_clone_pip_cache  Removed
 Network farmadata_clone_default  Removed
