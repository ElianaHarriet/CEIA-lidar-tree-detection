#!/usr/bin/env python3
"""Visualización de perfil lateral (vista de costado) de tiles"""

import laspy
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path


def visualize_profile(tiles_pattern='data/01_raw_tiles/Taller*.laz', sample_rate=0.1):
    """Visualiza perfil lateral (YZ) de las tiles"""
    
    tiles_dir = Path('data/01_raw_tiles')
    tile_files = sorted(list(tiles_dir.glob(tiles_pattern.split('/')[-1])))
    
    print(f"📊 Visualizando perfil lateral de {len(tile_files)} tiles...")
    
    # Crear figura
    fig, axes = plt.subplots(1, 2, figsize=(18, 8))
    fig.suptitle('Vista de Costado (Perfil Lateral) - Tiles LiDAR', fontsize=16, fontweight='bold')
    
    colors = ['#2E86AB', '#A23B72']  # Azul, Magenta
    
    # Panel 1: Vista YZ (perfil desde el costado)
    ax1 = axes[0]
    ax1.set_title('Perfil YZ - Vista lateral (desde el costado)', fontsize=14, fontweight='bold')
    ax1.set_xlabel('Y (m) - Dirección Norte', fontsize=12)
    ax1.set_ylabel('Z (m) - Elevación', fontsize=12)
    ax1.grid(True, alpha=0.3)
    
    # Panel 2: Vista XZ (perfil desde el frente)
    ax2 = axes[1]
    ax2.set_title('Perfil XZ - Vista frontal', fontsize=14, fontweight='bold')
    ax2.set_xlabel('X (m) - Dirección Este', fontsize=12)
    ax2.set_ylabel('Z (m) - Elevación', fontsize=12)
    ax2.grid(True, alpha=0.3)
    
    overlap_ymin = None
    overlap_ymax = None
    
    for i, tile_path in enumerate(tile_files):
        print(f"\n🧩 {tile_path.name}")
        
        las = laspy.read(tile_path)
        n_points = len(las.points)
        n_sample = max(5000, int(n_points * sample_rate))
        indices = np.random.choice(n_points, n_sample, replace=False)
        
        x = las.x[indices]
        y = las.y[indices]
        z = las.z[indices]
        
        bounds = {
            'ymin': las.y.min(), 'ymax': las.y.max(),
            'zmin': las.z.min(), 'zmax': las.z.max()
        }
        
        print(f"   Puntos: {n_points:,} (muestra: {n_sample:,})")
        print(f"   Y: [{bounds['ymin']:.1f} → {bounds['ymax']:.1f}]")
        print(f"   Z: [{bounds['zmin']:.1f} → {bounds['zmax']:.1f}]")
        
        # Vista YZ (perfil desde el costado)
        ax1.scatter(y, z, c=colors[i], alpha=0.6, s=1, label=f"Tile {i}")
        
        # Vista XZ (perfil desde el frente)
        ax2.scatter(x, z, c=colors[i], alpha=0.6, s=1, label=f"Tile {i}")
        
        # Calcular overlap
        if i == 0:
            overlap_ymin = bounds['ymax']
        else:
            overlap_ymax = bounds['ymin']
            if overlap_ymax < overlap_ymin:
                overlap_ymin, overlap_ymax = overlap_ymax, overlap_ymin
    
    # Marcar zona de overlap en vista YZ
    if overlap_ymin and overlap_ymax:
        overlap_size = overlap_ymax - overlap_ymin
        print(f"\n✅ ZONA DE OVERLAP:")
        print(f"   Y: [{overlap_ymin:.1f} → {overlap_ymax:.1f}]")
        print(f"   Ancho: {overlap_size:.1f}m")
        
        zmin_all = min(las.z.min() for las in [laspy.read(f) for f in tile_files])
        zmax_all = max(las.z.max() for las in [laspy.read(f) for f in tile_files])
        
        ax1.axvline(x=overlap_ymin, color='red', linewidth=2, linestyle='--', label='Límite overlap')
        ax1.axvline(x=overlap_ymax, color='red', linewidth=2, linestyle='--')
        ax1.axvspan(overlap_ymin, overlap_ymax, color='yellow', alpha=0.3, label=f'Overlap ({overlap_size:.0f}m)')
        
        # Anotaciones
        ax1.text(overlap_ymin, zmax_all - 2, f'Y={overlap_ymin:.0f}', 
                rotation=90, va='bottom', fontsize=10, color='red', fontweight='bold')
        ax1.text(overlap_ymax, zmax_all - 2, f'Y={overlap_ymax:.0f}', 
                rotation=90, va='bottom', fontsize=10, color='red', fontweight='bold')
    
    # Leyendas
    ax1.legend(loc='upper left', fontsize=11)
    ax2.legend(loc='upper left', fontsize=11)
    
    plt.tight_layout()
    
    # Guardar
    output_file = Path('outputs/figures/tiles_profile_lateral.png')
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"\n💾 Figura guardada en: {output_file}")
    
    plt.show()


if __name__ == '__main__':
    visualize_profile()
