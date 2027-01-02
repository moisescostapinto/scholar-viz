#!/usr/bin/env bash
# Gera o pacote .deb do Scholar Viz para Ubuntu/Debian.
#
# Uso:  bash packaging/build-deb.sh
# Saída: dist-deb/scholar-viz_<versao>_all.deb
#
# O pacote instala:
#   /usr/bin/scholar-viz                      → launcher (GUI ou CLI com argumentos)
#   /usr/lib/scholar-viz/                     → código-fonte da aplicação
#   /usr/lib/scholar-viz/vendor/              → bibtexparser e rispy embutidas
#   /usr/share/applications/scholar-viz.desktop → entrada no menu de aplicativos
#   /usr/share/icons/.../scholar-viz.png      → ícone
#
# Dependências via apt (declaradas no control): python3>=3.10, python3-tk,
# python3-matplotlib, python3-networkx.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

VERSION="1.7.0"
STAGING="build-deb/scholar-viz"
OUT_DIR="dist-deb"
DEB="$OUT_DIR/scholar-viz_${VERSION}_all.deb"

echo ">>> Preparando estrutura em $STAGING"
rm -rf build-deb
mkdir -p "$STAGING/DEBIAN" \
         "$STAGING/usr/bin" \
         "$STAGING/usr/lib/scholar-viz" \
         "$STAGING/usr/share/applications" \
         "$STAGING/usr/share/icons/hicolor/256x256/apps" \
         "$STAGING/usr/share/doc/scholar-viz" \
         "$OUT_DIR"

# 1. Código da aplicação
cp app.py cli.py "$STAGING/usr/lib/scholar-viz/"
cp -r scholar_viz "$STAGING/usr/lib/scholar-viz/"
find "$STAGING/usr/lib/scholar-viz" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true

# 2. Bibliotecas puras em Python embutidas (evita depender de pacotes do distro)
VENDOR="$STAGING/usr/lib/scholar-viz/vendor"
mkdir -p "$VENDOR"
for lib in bibtexparser rispy; do
    LIB_DIR="$(python3 -c "import $lib, os; print(os.path.dirname($lib.__file__))")"
    echo ">>> Embutindo $lib de $LIB_DIR"
    cp -r "$LIB_DIR" "$VENDOR/"
done
find "$VENDOR" -name __pycache__ -type d -exec rm -rf {} + 2>/dev/null || true
find "$VENDOR" -name "*.pyc" -delete

# 3. Launcher /usr/bin/scholar-viz
cat > "$STAGING/usr/bin/scholar-viz" <<'EOF'
#!/bin/sh
# Scholar Viz — abre a interface gráfica; com argumentos, equivale ao CLI.
LIB=/usr/lib/scholar-viz
export PYTHONPATH="$LIB/vendor${PYTHONPATH:+:$PYTHONPATH}"
exec python3 "$LIB/app.py" "$@"
EOF
chmod 755 "$STAGING/usr/bin/scholar-viz"

# 4. Entrada no menu de aplicativos
cat > "$STAGING/usr/share/applications/scholar-viz.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Scholar Viz
Comment=Visualizações para biblioteca exportada do Google Acadêmico
Exec=scholar-viz
Icon=scholar-viz
StartupWMClass=Scholarviz
Terminal=false
Categories=Science;Education;Utility;
Keywords=academic;references;bibliography;visualization;
EOF

# 5. Ícone (256x256, gerado com matplotlib)
python3 - "$STAGING/usr/share/icons/hicolor/256x256/apps/scholar-viz.png" <<'EOF'
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

path = sys.argv[1]
fig = plt.figure(figsize=(2.56, 2.56), dpi=100)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")
ax.add_patch(FancyBboxPatch((0.02, 0.02), 0.96, 0.96,
                            boxstyle="round,pad=0.02,rounding_size=0.18",
                            fc="#2563eb", ec="none"))
for x, h in [(0.18, 0.30), (0.38, 0.52), (0.58, 0.72), (0.78, 0.44)]:
    ax.add_patch(Rectangle((x, 0.22), 0.12, h, fc="white"))
fig.savefig(path, dpi=100)
print(">>> Ícone gerado:", path)
EOF

# 6. Documentação, licença e exemplos (sem artefatos gerados nos testes)
cp README.md LICENSE "$STAGING/usr/share/doc/scholar-viz/"
cp -r exemplos "$STAGING/usr/share/doc/scholar-viz/"
find "$STAGING/usr/share/doc/scholar-viz/exemplos" \
    \( -name "*_relatorio.html" -o -name "*_graficos" \) -exec rm -rf {} + 2>/dev/null || true

# 7. Controle do pacote
INSTALLED_SIZE="$(du -sk "$STAGING/usr" | cut -f1)"
cat > "$STAGING/DEBIAN/control" <<EOF
Package: scholar-viz
Version: $VERSION
Section: science
Priority: optional
Architecture: all
Maintainer: Moisés Costa Pinto
Depends: python3 (>= 3.10), python3-tk, python3-matplotlib (>= 3.4), python3-networkx, python3-wordcloud, python3-pil, python3-openpyxl, python3-xlrd
Installed-Size: $INSTALLED_SIZE
Description: Visualizações para biblioteca exportada do Google Acadêmico
 O Scholar Viz importa exportações manuais do Google Acadêmico (BibTeX,
 RIS ou CSV) e gera relatórios HTML com gráficos de publicações por ano,
 autores, termos frequentes, periódicos e eventos, citações e rede de
 coautoria, além de exportar cada gráfico em PNG individual.
EOF

echo ">>> Gerando $DEB"
dpkg-deb --root-owner-group --build "$STAGING" "$DEB"
echo ">>> Pronto:"
ls -la "$DEB"
