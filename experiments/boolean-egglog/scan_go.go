package main

import (
	"bufio"
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"go/ast"
	"go/format"
	"go/parser"
	"go/token"
	"io/fs"
	"log"
	"os"
	"path/filepath"
	"strings"
)

type Expr struct {
	Op   string `json:"op,omitempty"`
	Args []Expr `json:"args,omitempty"`
	Var  string `json:"var,omitempty"`
	Lit  *bool  `json:"lit,omitempty"`
}
type Candidate struct {
	File string `json:"file"`
	Line int    `json:"line"`
	Expr Expr   `json:"expr"`
}

func project(set *token.FileSet, expr ast.Expr) Expr {
	switch e := expr.(type) {
	case *ast.ParenExpr:
		return project(set, e.X)
	case *ast.UnaryExpr:
		if e.Op == token.NOT {
			return Expr{Op: "not", Args: []Expr{project(set, e.X)}}
		}
	case *ast.BinaryExpr:
		switch e.Op {
		case token.LAND:
			return Expr{Op: "and", Args: []Expr{project(set, e.X), project(set, e.Y)}}
		case token.LOR:
			return Expr{Op: "or", Args: []Expr{project(set, e.X), project(set, e.Y)}}
		}
	case *ast.Ident:
		if e.Name == "true" || e.Name == "false" {
			literal := e.Name == "true"
			return Expr{Lit: &literal}
		}
	}
	var b bytes.Buffer
	if err := format.Node(&b, set, expr); err != nil {
		log.Fatal(err)
	}
	return Expr{Var: b.String()}
}
func main() {
	if len(os.Args) != 2 {
		log.Fatal("usage: scan_go.go <Go source root>")
	}
	set := token.NewFileSet()
	out := bufio.NewWriter(os.Stdout)
	enc := json.NewEncoder(out)
	manifest := sha256.New()
	root := os.Args[1]
	files, expressions := 0, 0
	err := filepath.WalkDir(root, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		name := d.Name()
		if d.IsDir() {
			if name == "testdata" || name == "vendor" {
				return filepath.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_test.go") {
			return nil
		}
		if files >= 6000 {
			return fmt.Errorf("file limit exceeded")
		}
		source, e := os.ReadFile(path)
		if e != nil {
			return e
		}
		f, e := parser.ParseFile(set, path, source, parser.SkipObjectResolution)
		if e != nil {
			return e
		}
		files++
		rel, e := filepath.Rel(root, path)
		if e != nil {
			return e
		}
		fmt.Fprintf(manifest, "%s %x\n", filepath.ToSlash(rel), sha256.Sum256(source))
		ast.Inspect(f, func(n ast.Node) bool {
			isBoolean := false
			switch n := n.(type) {
			case *ast.UnaryExpr:
				isBoolean = n.Op == token.NOT
			case *ast.BinaryExpr:
				isBoolean = n.Op == token.LAND || n.Op == token.LOR
			}
			if isBoolean {
				expressions++
				if expressions > 100000 {
					log.Fatal("expression limit exceeded")
				}
				if e := enc.Encode(Candidate{rel, set.Position(n.Pos()).Line, project(set, n.(ast.Expr))}); e != nil {
					log.Fatal(e)
				}
			}
			return true
		})
		return nil
	})
	if err != nil {
		log.Fatal(err)
	}
	if err := out.Flush(); err != nil {
		log.Fatal(err)
	}
	log.Printf("Go files: %d; expressions: %d; source manifest SHA-256: %x", files, expressions, manifest.Sum(nil))
}
