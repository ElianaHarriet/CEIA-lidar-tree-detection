<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<!--
  Paleta sincronizada con herramientas/scripts/_common.py (GRUPO_COLORS).
  Dominante #1a6b3c, Subdominante #c1660f. Antes este .qml usaba la paleta
  Material Design (#2E7D32 / #EF6C00) y los colores no coincidian con los del
  mapa impreso que genera render_productos.py.

  Regenerar si cambia GRUPO_COLORS en _common.py; los valores RGB de abajo son
  la traduccion hex->rgba que espera QGIS.
-->
<qgis version="3.28"><renderer-v2 type="categorizedSymbol" attr="predicted_species"><categories><category value="Dominante" symbol="0"/><category value="Subdominante" symbol="1"/></categories><symbols><symbol name="0" type="marker"><layer class="SimpleMarker" locked="0" pass="0"><prop k="color" v="26,107,60,255"/><prop k="size" v="2"/><prop k="outline_color" v="0,0,0,255"/></layer></symbol><symbol name="1" type="marker"><layer class="SimpleMarker" locked="0" pass="0"><prop k="color" v="193,102,15,255"/><prop k="size" v="2"/><prop k="outline_color" v="0,0,0,255"/></layer></symbol></symbols></renderer-v2></qgis>
