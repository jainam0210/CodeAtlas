package api

import "eval.example/fixture/middle"

type Public = middle.Middle

func Value() int { return middle.Value() }
