.PHONY: all run repl test install docker clean help r s l v d app dmg macos deb install-linux ico icons simulados mobile mobile-ios swift xcode

all: run

help:
	@echo "⚡ DevOpsHeroCLI (dh) - Atalhos de Execução Rápida"
	@echo "  make (ou make run) - Inicia a interface visual completa (./dh)"
	@echo "  make mobile        - Inicia o app mobile Expo com cache limpo (devopshero-mobile)"
	@echo "  make mobile-ios    - Compila e roda o app Expo no simulador iOS (macOS)"
	@echo "  make swift         - Abre o projeto nativo SwiftUI no Xcode"
	@echo "  make r             - Inicia o modo REPL rápido (./dh r)"
	@echo "  make s             - Exibe estatísticas e XP do perfil (./dh s)"
	@echo "  make l             - Lista o catálogo das 80 missões (./dh l)"
	@echo "  make v             - Executa validação de todas as missões (./dh v)"
	@echo "  make d             - Diagnóstico de SO e compatibilidade (./dh d)"
	@echo "  make icons         - Gera todos os ícones (desktop, iOS, Android) de assets/icon-artwork.png"
	@echo "  make simulados     - Copia data/simulados para a CLI, o app Expo e o app SwiftUI"
	@echo "  make dmg (ou app)  - Gera instalador macOS (dist/DevOpsHero.dmg)"
	@echo "  make deb           - Gera instalador Debian/Ubuntu (.deb) em dist/"
	@echo "  make install-linux - Instala atalho oficial no menu e PATH no Linux"
	@echo "  make test          - Executa a suíte de testes unitários"
	@echo "  make docker        - Executa em contêiner Docker isolado"
	@echo "  make clean         - Limpa arquivos temporários e caches"

mobile:
	cd devopshero-mobile && npx expo start --clear

mobile-ios:
	cd devopshero-mobile && npx expo run:ios

swift xcode:
	open devopshero-ios-swiftui/DevOpsHero.xcodeproj

install:
	./dh --help >/dev/null

run:
	./dh

r repl:
	./dh r

s stats:
	./dh s

l list:
	./dh l

d doctor:
	./dh d

v verify:
	./dh v

test:
	@./dh --help >/dev/null 2>&1 || true
	@if .venv/bin/python -c 'import sys' >/dev/null 2>&1; then \
		.venv/bin/python -m unittest discover tests; \
	else \
		python3 -m unittest discover tests; \
	fi

icons:
	./scripts/build_icons.sh

simulados:
	python3 scripts/sync_simulados.py

app dmg macos:
	./scripts/build_macos_app.sh

deb:
	python3 scripts/build_linux_deb.py

install-linux:
	./scripts/install_linux.sh

docker:
	docker compose -f docker/docker-compose.yml run --rm devopshero

clean:
	rm -rf build *.egg-info .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov dist/DevOpsHero.app
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.py[cod]" -delete
	find . -type f -name ".DS_Store" -delete
