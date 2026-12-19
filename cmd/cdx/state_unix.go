//go:build !windows

package main

import (
	"context"
	"os"
)

func replaceStateSnapshot(_ context.Context, temporary, target string) error {
	return os.Rename(temporary, target)
}
