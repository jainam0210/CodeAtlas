"""Curated framework list (SPEC §12): dependency or import name -> (display name, category).

Detection is by exact dependency name in a manifest, or by an import of that external when
no manifest names it (Java/Kotlin/C++ have no manifest parser). Matching is
case-insensitive; a name ending in ``/`` or ``.`` matches as a prefix (scoped packages,
Go module paths, JVM packages).
"""

from __future__ import annotations

FRAMEWORKS: dict[str, tuple[str, str]] = {
    # Python
    "django": ("Django", "web"),
    "flask": ("Flask", "web"),
    "fastapi": ("FastAPI", "web"),
    "starlette": ("Starlette", "web"),
    "tornado": ("Tornado", "web"),
    "aiohttp": ("aiohttp", "web"),
    "sanic": ("Sanic", "web"),
    "pyramid": ("Pyramid", "web"),
    "litestar": ("Litestar", "web"),
    "sqlalchemy": ("SQLAlchemy", "orm"),
    "sqlmodel": ("SQLModel", "orm"),
    "peewee": ("peewee", "orm"),
    "tortoise-orm": ("Tortoise ORM", "orm"),
    "alembic": ("Alembic", "migrations"),
    "pydantic": ("Pydantic", "validation"),
    "celery": ("Celery", "queue"),
    "rq": ("RQ", "queue"),
    "pytest": ("pytest", "testing"),
    "hypothesis": ("Hypothesis", "testing"),
    "click": ("Click", "cli"),
    "typer": ("Typer", "cli"),
    "requests": ("Requests", "http-client"),
    "httpx": ("HTTPX", "http-client"),
    "numpy": ("NumPy", "data"),
    "pandas": ("pandas", "data"),
    "torch": ("PyTorch", "ml"),
    "tensorflow": ("TensorFlow", "ml"),
    "scikit-learn": ("scikit-learn", "ml"),
    "streamlit": ("Streamlit", "ui"),
    # JavaScript / TypeScript
    "react": ("React", "ui"),
    "react-dom": ("React DOM", "ui"),
    "next": ("Next.js", "web"),
    "vue": ("Vue", "ui"),
    "nuxt": ("Nuxt", "web"),
    "svelte": ("Svelte", "ui"),
    "@sveltejs/kit": ("SvelteKit", "web"),
    "@angular/core": ("Angular", "ui"),
    "solid-js": ("Solid", "ui"),
    "express": ("Express", "web"),
    "koa": ("Koa", "web"),
    "fastify": ("Fastify", "web"),
    "hono": ("Hono", "web"),
    "@nestjs/core": ("NestJS", "web"),
    "@remix-run/node": ("Remix", "web"),
    "astro": ("Astro", "web"),
    "prisma": ("Prisma", "orm"),
    "@prisma/client": ("Prisma", "orm"),
    "typeorm": ("TypeORM", "orm"),
    "sequelize": ("Sequelize", "orm"),
    "mongoose": ("Mongoose", "orm"),
    "drizzle-orm": ("Drizzle", "orm"),
    "jest": ("Jest", "testing"),
    "vitest": ("Vitest", "testing"),
    "mocha": ("Mocha", "testing"),
    "@playwright/test": ("Playwright", "testing"),
    "cypress": ("Cypress", "testing"),
    "vite": ("Vite", "build"),
    "webpack": ("webpack", "build"),
    "esbuild": ("esbuild", "build"),
    "tailwindcss": ("Tailwind CSS", "ui"),
    "axios": ("axios", "http-client"),
    "zod": ("Zod", "validation"),
    "redux": ("Redux", "state"),
    "@reduxjs/toolkit": ("Redux Toolkit", "state"),
    "zustand": ("Zustand", "state"),
    "@tanstack/react-query": ("TanStack Query", "state"),
    "electron": ("Electron", "desktop"),
    "commander": ("Commander", "cli"),
    "yargs": ("yargs", "cli"),
    # Go
    "github.com/gin-gonic/gin": ("Gin", "web"),
    "github.com/labstack/echo/": ("Echo", "web"),
    "github.com/gofiber/fiber/": ("Fiber", "web"),
    "github.com/go-chi/chi/": ("chi", "web"),
    "github.com/gorilla/mux": ("Gorilla mux", "web"),
    "gorm.io/gorm": ("GORM", "orm"),
    "github.com/spf13/cobra": ("Cobra", "cli"),
    "github.com/stretchr/testify": ("testify", "testing"),
    "google.golang.org/grpc": ("gRPC", "rpc"),
    # Rust
    "actix-web": ("Actix Web", "web"),
    "axum": ("axum", "web"),
    "rocket": ("Rocket", "web"),
    "warp": ("warp", "web"),
    "tokio": ("Tokio", "async-runtime"),
    "serde": ("Serde", "serialization"),
    "diesel": ("Diesel", "orm"),
    "sqlx": ("SQLx", "orm"),
    "clap": ("clap", "cli"),
    "reqwest": ("reqwest", "http-client"),
    "tonic": ("tonic", "rpc"),
    # JVM (by package prefix of imports)
    "org.springframework.": ("Spring", "web"),
    "io.micronaut.": ("Micronaut", "web"),
    "io.quarkus.": ("Quarkus", "web"),
    "io.ktor.": ("Ktor", "web"),
    "jakarta.persistence.": ("Jakarta Persistence", "orm"),
    "javax.persistence.": ("Java Persistence", "orm"),
    "org.hibernate.": ("Hibernate", "orm"),
    "org.junit.": ("JUnit", "testing"),
    "org.mockito.": ("Mockito", "testing"),
    "kotlinx.coroutines.": ("kotlinx.coroutines", "async-runtime"),
    # C / C++
    "gtest/": ("GoogleTest", "testing"),
    "boost/": ("Boost", "library"),
    "qt": ("Qt", "ui"),
}

#: Endpoint detector framework id -> display name (endpoints are detected per framework).
ENDPOINT_FRAMEWORKS: dict[str, str] = {
    "fastapi": "FastAPI",
    "flask": "Flask",
    "django": "Django",
    "express": "Express",
    "nestjs": "NestJS",
    "nextjs": "Next.js",
    "spring": "Spring",
    "gin": "Gin",
    "echo": "Echo",
    "chi": "chi",
    "net/http": "net/http",
    "axum": "axum",
    "actix": "Actix Web",
    "ktor": "Ktor",
}


def match_framework(name: str) -> tuple[str, str] | None:
    lowered = name.lower()
    hit = FRAMEWORKS.get(lowered)
    if hit is not None:
        return hit
    for key, value in FRAMEWORKS.items():
        if key.endswith(("/", ".")) and (lowered.startswith(key) or lowered == key[:-1]):
            return value
    return None
