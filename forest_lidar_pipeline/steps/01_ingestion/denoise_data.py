### DRAFT ###
def remove_outliers(input_tile, output_tile):
    pipeline = [
        input_tile,
        {
            "type": "filters.outlier",
            "method": "statistical",
            "mean_k": 8,
            "multiplier": 3.0
        },
        {
            "type": "filters.range",
            "limits": "Z[-10:100]" # Ejemplo: eliminar puntos locos por debajo de -10m o arriba de 100m
        },
        output_tile
    ]
    # ... ejecutar pipeline ...