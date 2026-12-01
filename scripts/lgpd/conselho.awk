# Grupos (UF, município, conselho do prescritor) no CSV bruto do SNGPC. Uma linha por conselho.
NR > 1 && $9 ~ /^"(CRM|CRO|RMS|CRMV)"$/ { g[$3 SUBSEP $4 SUBSEP $9]++ }
END {
    for (i in g) {
        split(i, p, SUBSEP)
        c = p[3]; gsub(/"/, "", c)
        n[c]++
        t[c] += g[i]
        if (g[i] < 5) k[c]++
        if (g[i] == 1) u[c]++
    }
    printf "%-8s %14s %12s %16s %14s\n", "conselho", "dispensacoes", "municipios", "com_k_menor_5", "com_uma_so"
    for (c in n)
        printf "%-8s %14d %12d %9d (%4.1f%%) %6d (%4.1f%%)\n", c, t[c], n[c], k[c], 100 * k[c] / n[c], u[c], 100 * u[c] / n[c] | "sort -k2 -n -r"
}
