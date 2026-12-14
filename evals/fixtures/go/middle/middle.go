package middle

import parent "eval.example/fixture/base"

type Middle struct{ parent.Base }

func Value() int { return parent.Shared() }
