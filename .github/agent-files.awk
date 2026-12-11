FNR == 1 { seen[FILENAME] = 1 }
FILENAME ~ /CLAUDE\.md$/ {
  if (FNR == 1 ? $0 != "@AGENTS.md" : FNR == 2) {
    print FILENAME ": must be exactly @AGENTS.md"; failed = 1
  }
  next
}
FNR == 31 { print FILENAME ": more than 30 lines"; failed = 1 }
length > 100 { print FILENAME ":" FNR ": wider than 100 bytes"; failed = 1 }
FNR == 1 && !/^# / { print FILENAME ": line 1 must be the # title"; failed = 1 }
FNR > 1 && /^# / { print FILENAME ":" FNR ": only line 1 is a # title"; failed = 1 }
/^##/ && !/^## (Layout|Rules|Workflow)$/ {
  print FILENAME ":" FNR ": sections are Layout, Rules and Workflow only"; failed = 1
}
END {
  for (i = 1; i < ARGC; i++) if (!(ARGV[i] in seen)) { print ARGV[i] ": empty"; failed = 1 }
  exit failed
}
