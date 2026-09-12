project = "LiDAR Bosque Nativo"
author = "FIUBA CEIA con INTA Yuto"
release = "1.0 - septiembre 2026"
description = "Detección y clasificación de árboles en bosque nativo con LiDAR e inteligencia artificial. Primera versión septiembre 2026."
extensions = ["myst_parser", "sphinx_design", "sphinxcontrib.mermaid"]
templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store", "02_classification/README.md", "informes/2026*", "misc/*", "plans/*"]
html_theme = "furo"
html_title = "LiDAR Bosque Nativo"
html_theme_options = {
    "light_css_variables": {
        "color-brand-primary": "#2e7d32",
        "color-brand-content": "#2e7d32",
    },
    "dark_css_variables": {
        "color-brand-primary": "#81c784",
        "color-brand-content": "#81c784",
    },
}
html_static_path = ["assets", "_static"]
html_css_files = ["custom.css"]
html_js_files = []
html_favicon = "_static/favicon.ico"
html_logo = "_static/favicon.png"
mermaid_version = "11.12.1"
mermaid_init_js = "mermaid.initialize({startOnLoad:true, theme:'default', flowchart:{nodeSpacing:28, rankSpacing:72, curve:'basis', padding:6, htmlLabels:true}, themeVariables:{fontSize:'22px', fontFamily:'Inter, sans-serif', lineColor:'#2e7d32', primaryColor:'#e8f5e9', primaryBorderColor:'#2e7d32'}});"
myst_enable_extensions = ["colon_fence", "deflist", "html_image"]
myst_heading_anchors = 3
language = "es"
