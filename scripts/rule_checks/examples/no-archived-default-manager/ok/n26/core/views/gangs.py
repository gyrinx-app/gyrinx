def gang_sheet(gang):
    return gang.miniature_set.filter(archived=False)
