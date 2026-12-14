package com.acme

open class Repo {
    open fun find(id: Int): String = "item$id"
}

class CachedRepo : Repo() {
    override fun find(id: Int): String = super.find(id)
}

fun makeRepo(): Repo = CachedRepo()
