-- Enable PostgreSQL extensions for SentinelVision
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";      -- Fast text search on event descriptions
CREATE EXTENSION IF NOT EXISTS "postgis";       -- Geospatial queries for camera zones/geofences
