"""
Visualización del Reporte de EDA Espacial.

Este script lee el reporte JSON generado por eda_spatial.py y crea
visualizaciones para interpretar la calidad de los tiles.
"""
import json
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path
import seaborn as sns

sns.set_style("whitegrid")


def load_report(report_path: Path) -> dict:
    """Carga el reporte JSON."""
    with open(report_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def plot_density_comparison(tiles: list, output_dir: Path):
    """
    Crea un gráfico de barras comparando la densidad de puntos entre tiles.
    """
    fig, ax = plt.subplots(figsize=(12, 6))
    
    # Extraer datos
    tile_names = [t['file'].replace('_tile_', '\n') for t in tiles]
    densities = [t['density_points_per_sqm'] for t in tiles]
    quality = [t['quality_flags']['passes_quality_check'] for t in tiles]
    
    # Colores según calidad
    colors = ['#2ecc71' if q else '#e74c3c' for q in quality]
    
    # Crear gráfico
    bars = ax.bar(range(len(tile_names)), densities, color=colors, alpha=0.7, edgecolor='black')
    ax.set_xticks(range(len(tile_names)))
    ax.set_xticklabels(tile_names, rotation=45, ha='right', fontsize=9)
    ax.set_ylabel('Densidad (puntos/m²)', fontsize=12, fontweight='bold')
    ax.set_xlabel('Tiles', fontsize=12, fontweight='bold')
    ax.set_title('Comparación de Densidad de Puntos por Tile', fontsize=14, fontweight='bold')
    
    # Línea de referencia (mínimo recomendado)
    ax.axhline(y=1.0, color='red', linestyle='--', linewidth=2, label='Densidad mínima (1 pt/m²)')
    
    # Agregar valores sobre las barras
    for i, (bar, density) in enumerate(zip(bars, densities)):
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height,
                f'{density:.1f}',
                ha='center', va='bottom', fontsize=9, fontweight='bold')
    
    ax.legend()
    plt.tight_layout()
    plt.savefig(output_dir / 'density_comparison.png', dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Gráfico guardado: density_comparison.png")


def plot_height_distributions(tiles: list, output_dir: Path):
    """
    Crea histogramas de distribución de alturas para cada tile.
    """
    n_tiles = len(tiles)
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    axes = axes.flatten()
    
    for idx, tile in enumerate(tiles):
        if idx >= 4:  # Limitar a 4 tiles
            break
            
        ax = axes[idx]
        
        height_dist = tile['height_distribution']
        if height_dist is None:
            ax.text(0.5, 0.5, 'Tile vacío', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(tile['file'])
            continue
        
        # Calcular centros de bins
        bins = height_dist['bins']
        counts = height_dist['counts']
        bin_centers = [(bins[i] + bins[i+1])/2 for i in range(len(bins)-1)]
        
        # Crear histograma
        ax.bar(bin_centers, counts, width=np.diff(bins), alpha=0.7, 
               color='#3498db', edgecolor='black')
        
        # Estadísticas
        mean = height_dist['mean']
        std = height_dist['std']
        p50 = height_dist['percentiles']['p50']
        
        # Líneas de referencia
        ax.axvline(mean, color='red', linestyle='--', linewidth=2, label=f'Media: {mean:.2f}m')
        ax.axvline(p50, color='green', linestyle='--', linewidth=2, label=f'Mediana: {p50:.2f}m')
        
        ax.set_xlabel('Altura (m)', fontsize=10)
        ax.set_ylabel('Cantidad de puntos', fontsize=10)
        ax.set_title(tile['file'].replace('_tile_', ' '), fontsize=11, fontweight='bold')
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)
    
    # Ocultar ejes sobrantes si hay menos de 4 tiles
    for idx in range(n_tiles, 4):
        axes[idx].set_visible(False)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'height_distributions.png', dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Gráfico guardado: height_distributions.png")


def plot_spatial_coverage(tiles: list, output_dir: Path):
    """
    Visualiza la cobertura espacial de cada tile.
    """
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    axes = axes.flatten()
    
    for idx, tile in enumerate(tiles):
        if idx >= 4:
            break
            
        ax = axes[idx]
        
        spatial_gaps = tile.get('spatial_gaps')
        if spatial_gaps is None:
            ax.text(0.5, 0.5, 'Sin datos', ha='center', va='center', transform=ax.transAxes)
            ax.set_title(tile['file'])
            continue
        
        coverage = spatial_gaps['coverage_ratio'] * 100
        empty_cells = spatial_gaps['empty_cells']
        total_cells = spatial_gaps['total_cells']
        filled_cells = total_cells - empty_cells
        
        # Gráfico de pie
        sizes = [filled_cells, empty_cells]
        colors = ['#2ecc71', '#e74c3c']
        labels = [f'Celdas con datos\n({filled_cells})', f'Celdas vacías\n({empty_cells})']
        explode = (0.05, 0.05)
        
        wedges, texts, autotexts = ax.pie(sizes, explode=explode, labels=labels, colors=colors,
                                           autopct='%1.1f%%', shadow=True, startangle=90)
        
        for autotext in autotexts:
            autotext.set_color('white')
            autotext.set_fontweight('bold')
            autotext.set_fontsize(10)
        
        ax.set_title(f"{tile['file']}\nCobertura: {coverage:.1f}%", 
                     fontsize=11, fontweight='bold')
    
    # Ocultar ejes sobrantes
    for idx in range(len(tiles), 4):
        axes[idx].set_visible(False)
    
    plt.tight_layout()
    plt.savefig(output_dir / 'spatial_coverage.png', dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Gráfico guardado: spatial_coverage.png")


def plot_quality_summary(summary: dict, tiles: list, output_dir: Path):
    """
    Crea un resumen visual de la calidad general.
    """
    fig = plt.figure(figsize=(14, 8))
    gs = fig.add_gridspec(2, 3, hspace=0.3, wspace=0.3)
    
    # 1. Torta de tiles por calidad
    ax1 = fig.add_subplot(gs[0, 0])
    passing = summary['tiles_passing_quality']
    failing = summary['valid_tiles'] - passing
    
    if failing > 0:
        sizes = [passing, failing]
        colors = ['#2ecc71', '#e74c3c']
        labels = ['Pasan calidad', 'No pasan']
        ax1.pie(sizes, labels=labels, colors=colors, autopct='%1.1f%%',
                startangle=90, textprops={'fontweight': 'bold'})
    else:
        sizes = [passing]
        colors = ['#2ecc71']
        labels = ['Pasan calidad']
        ax1.pie(sizes, labels=labels, colors=colors, autopct='100%%',
                startangle=90, textprops={'fontweight': 'bold'})
    
    ax1.set_title('Estado de Calidad de Tiles', fontweight='bold')
    
    # 2. Estadísticas de densidad
    ax2 = fig.add_subplot(gs[0, 1])
    ax2.axis('off')
    
    stats_text = f"""
    ESTADÍSTICAS DE DENSIDAD
    
    Total de Tiles: {summary['total_tiles']}
    Tiles Válidos: {summary['valid_tiles']}
    Tiles Vacíos: {summary['empty_tiles']}
    
    Densidad (puntos/m²):
    • Mínima: {summary['density_statistics']['min']:.2f}
    • Máxima: {summary['density_statistics']['max']:.2f}
    • Media: {summary['density_statistics']['mean']:.2f}
    • Mediana: {summary['density_statistics']['median']:.2f}
    
    Total Puntos: {summary['total_points']:,}
    """
    
    ax2.text(0.1, 0.5, stats_text, transform=ax2.transAxes,
             fontsize=11, verticalalignment='center',
             fontfamily='monospace', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.3))
    
    # 3. Flags de calidad por tile
    ax3 = fig.add_subplot(gs[0, 2])
    
    flags_to_check = ['sufficient_density', 'sufficient_points', 'has_vegetation', 
                      'good_coverage', 'height_variation']
    flag_names = ['Densidad OK', 'Puntos OK', 'Vegetación', 'Cobertura OK', 'Variación Z']
    
    matrix = []
    for tile in tiles:
        flags = tile.get('quality_flags', {})
        row = [flags.get(flag, False) for flag in flags_to_check]
        matrix.append(row)
    
    matrix_np = np.array(matrix, dtype=int)
    
    im = ax3.imshow(matrix_np.T, cmap='RdYlGn', aspect='auto', vmin=0, vmax=1)
    
    ax3.set_xticks(range(len(tiles)))
    ax3.set_xticklabels([t['file'][:15] + '...' if len(t['file']) > 15 else t['file'] 
                         for t in tiles], rotation=45, ha='right', fontsize=8)
    ax3.set_yticks(range(len(flag_names)))
    ax3.set_yticklabels(flag_names, fontsize=9)
    ax3.set_title('Flags de Calidad por Tile', fontweight='bold')
    
    # Agregar valores en las celdas
    for i in range(len(flags_to_check)):
        for j in range(len(tiles)):
            text = ax3.text(j, i, '✓' if matrix_np[j, i] else '✗',
                           ha="center", va="center", color="black", fontweight='bold', fontsize=12)
    
    # 4. Distribución de puntos por tile (bottom row)
    ax4 = fig.add_subplot(gs[1, :])
    
    tile_names = [t['file'][:20] for t in tiles]
    point_counts = [t['point_count'] for t in tiles]
    colors_bars = ['#3498db' if t['quality_flags']['passes_quality_check'] 
                   else '#e67e22' for t in tiles]
    
    bars = ax4.barh(tile_names, point_counts, color=colors_bars, alpha=0.7, edgecolor='black')
    ax4.set_xlabel('Cantidad de Puntos', fontweight='bold', fontsize=11)
    ax4.set_title('Distribución de Puntos por Tile', fontweight='bold', fontsize=12)
    ax4.grid(axis='x', alpha=0.3)
    
    # Agregar valores
    for i, (bar, count) in enumerate(zip(bars, point_counts)):
        width = bar.get_width()
        ax4.text(width, bar.get_y() + bar.get_height()/2.,
                f'{count:,}',
                ha='left', va='center', fontsize=9, fontweight='bold')
    
    plt.savefig(output_dir / 'quality_summary.png', dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✓ Gráfico guardado: quality_summary.png")


def generate_text_report(report: dict, output_dir: Path):
    """
    Genera un reporte de texto legible.
    """
    output_file = output_dir / 'eda_summary.txt'
    
    summary = report['summary']
    tiles = report['tiles']
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("REPORTE DE ANÁLISIS EXPLORATORIO DE DATOS (EDA) - LiDAR\n")
        f.write("=" * 80 + "\n\n")
        
        f.write("RESUMEN GENERAL\n")
        f.write("-" * 80 + "\n")
        f.write(f"Total de tiles analizados:     {summary['total_tiles']}\n")
        f.write(f"Tiles válidos:                 {summary['valid_tiles']}\n")
        f.write(f"Tiles vacíos:                  {summary['empty_tiles']}\n")
        f.write(f"Tiles con errores:             {summary['error_tiles']}\n")
        f.write(f"Tiles que pasan calidad:       {summary['tiles_passing_quality']}\n")
        f.write(f"Total de puntos:               {summary['total_points']:,}\n\n")
        
        f.write("ESTADÍSTICAS DE DENSIDAD (puntos/m²)\n")
        f.write("-" * 80 + "\n")
        f.write(f"Mínima:    {summary['density_statistics']['min']:>10.2f}\n")
        f.write(f"Máxima:    {summary['density_statistics']['max']:>10.2f}\n")
        f.write(f"Media:     {summary['density_statistics']['mean']:>10.2f}\n")
        f.write(f"Mediana:   {summary['density_statistics']['median']:>10.2f}\n\n")
        
        f.write("DETALLE POR TILE\n")
        f.write("=" * 80 + "\n\n")
        
        for tile in tiles:
            f.write(f"Archivo: {tile['file']}\n")
            f.write("-" * 80 + "\n")
            
            if tile.get('status') == 'error':
                f.write(f"  ⚠ ERROR: {tile.get('error_message', 'Desconocido')}\n\n")
                continue
            
            if tile.get('status') == 'empty':
                f.write("  ⚠ TILE VACÍO\n\n")
                continue
            
            f.write(f"  Puntos:           {tile['point_count']:,}\n")
            f.write(f"  Densidad:         {tile['density_points_per_sqm']:.2f} puntos/m²\n")
            f.write(f"  Área:             {tile['area_sqm']:.2f} m²\n\n")
            
            # Altura
            hd = tile['height_distribution']
            f.write(f"  Altura (m):\n")
            f.write(f"    Media:          {hd['mean']:.3f}\n")
            f.write(f"    Desv. Estándar: {hd['std']:.3f}\n")
            f.write(f"    Rango:          [{tile['bounds']['z_min']:.3f}, {tile['bounds']['z_max']:.3f}]\n")
            f.write(f"    Percentil 25:   {hd['percentiles']['p25']:.3f}\n")
            f.write(f"    Mediana:        {hd['percentiles']['p50']:.3f}\n")
            f.write(f"    Percentil 75:   {hd['percentiles']['p75']:.3f}\n\n")
            
            # Cobertura
            sg = tile['spatial_gaps']
            f.write(f"  Cobertura Espacial:\n")
            f.write(f"    Resolución grid: {sg['grid_resolution_m']} m\n")
            f.write(f"    Total celdas:    {sg['total_cells']}\n")
            f.write(f"    Celdas vacías:   {sg['empty_cells']}\n")
            f.write(f"    Ratio cobertura: {sg['coverage_ratio']*100:.1f}%\n\n")
            
            # Flags de calidad
            qf = tile['quality_flags']
            f.write(f"  Evaluación de Calidad:\n")
            status = "✓ PASA" if qf['passes_quality_check'] else "✗ NO PASA"
            f.write(f"    Estado: {status}\n")
            f.write(f"    - Densidad suficiente:     {'✓' if qf['sufficient_density'] else '✗'}\n")
            f.write(f"    - Cantidad de puntos:      {'✓' if qf['sufficient_points'] else '✗'}\n")
            f.write(f"    - Tiene vegetación:        {'✓' if qf['has_vegetation'] else '✗'}\n")
            f.write(f"    - Buena cobertura:         {'✓' if qf['good_coverage'] else '✗'}\n")
            f.write(f"    - Variación de altura:     {'✓' if qf['height_variation'] else '✗'}\n")
            f.write("\n")
        
        f.write("=" * 80 + "\n")
        f.write("FIN DEL REPORTE\n")
        f.write("=" * 80 + "\n")
    
    print(f"✓ Reporte de texto guardado: eda_summary.txt")


def main():
    """Ejecuta todas las visualizaciones."""
    # Rutas
    project_root = Path(__file__).parent.parent.parent
    report_path = project_root / "data" / "06_reporting" / "eda_report.json"
    output_dir = project_root / "outputs" / "figures"
    
    # Crear directorio de salida
    output_dir.mkdir(parents=True, exist_ok=True)
    
    print("\n" + "="*60)
    print("GENERANDO VISUALIZACIONES DEL REPORTE EDA")
    print("="*60 + "\n")
    
    # Cargar reporte
    report = load_report(report_path)
    tiles = report['tiles']
    summary = report['summary']
    
    print(f"Cargado reporte con {len(tiles)} tiles\n")
    
    # Generar visualizaciones
    plot_density_comparison(tiles, output_dir)
    plot_height_distributions(tiles, output_dir)
    plot_spatial_coverage(tiles, output_dir)
    plot_quality_summary(summary, tiles, output_dir)
    generate_text_report(report, output_dir)
    
    print(f"\n✅ Todas las visualizaciones guardadas en: {output_dir}")
    print("="*60 + "\n")


if __name__ == "__main__":
    main()
