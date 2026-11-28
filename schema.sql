-- Metadatos indexables en PostgreSQL. Los FITS permanecen en el almacenamiento
-- de archivos; ruta_archivo permite localizar el binario sin guardarlo en SQL.
CREATE TABLE IF NOT EXISTS observaciones (
    archivo_id          TEXT PRIMARY KEY,
    ruta_archivo        TEXT NOT NULL,
    telescopio          TEXT,
    instrumento         TEXT,
    objeto_celeste      TEXT,
    fecha_observacion   TIMESTAMPTZ,
    tiempo_exposicion   DOUBLE PRECISION,
    ra                  DOUBLE PRECISION,
    dec                 DOUBLE PRECISION,
    filtro              TEXT,
    tipo_exposicion     TEXT,
    configuracion_rendija TEXT,
    header_raw          JSONB NOT NULL,
    texto_semantico     TEXT NOT NULL DEFAULT '',
    tokens              TEXT[] NOT NULL DEFAULT '{}'
);

-- Permite actualizar la tabla de nueve campos usada en la primera entrega.
ALTER TABLE observaciones ADD COLUMN IF NOT EXISTS ruta_archivo TEXT;
ALTER TABLE observaciones ADD COLUMN IF NOT EXISTS filtro TEXT;
ALTER TABLE observaciones ADD COLUMN IF NOT EXISTS tipo_exposicion TEXT;
ALTER TABLE observaciones ADD COLUMN IF NOT EXISTS configuracion_rendija TEXT;
ALTER TABLE observaciones ADD COLUMN IF NOT EXISTS texto_semantico TEXT NOT NULL DEFAULT '';
ALTER TABLE observaciones ADD COLUMN IF NOT EXISTS tokens TEXT[] NOT NULL DEFAULT '{}';

CREATE INDEX IF NOT EXISTS idx_observaciones_fecha ON observaciones (fecha_observacion);
CREATE INDEX IF NOT EXISTS idx_observaciones_ra_dec ON observaciones (ra, dec);
CREATE INDEX IF NOT EXISTS idx_observaciones_filtro ON observaciones (filtro);
CREATE INDEX IF NOT EXISTS idx_observaciones_tipo_exposicion ON observaciones (tipo_exposicion);
CREATE INDEX IF NOT EXISTS idx_observaciones_rendija ON observaciones (configuracion_rendija);
CREATE INDEX IF NOT EXISTS idx_observaciones_header_raw ON observaciones USING GIN (header_raw);
