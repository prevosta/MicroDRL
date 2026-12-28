import json,collections
R=[json.loads(l) for l in open('C:/Workspace/MicroDRL/runs/army/solo-tests/cause/who.jsonl',encoding='utf8')]
print(R[0]['order'])
F=list(dict.fromkeys(r['fight'] for r in R))
for f in F:
    print('\n##',f,{w:'%d of %d won'%(sum(r['won'] for r in R if r['fight']==f and r['player']==w),sum(r['fight']==f and r['player']==w for r in R)) for w in('careful','solo-2')})
    for who in('careful','solo-2'):
        d=collections.Counter()
        for r in R:
            if r['fight']==f and r['player']==who: d.update(r['did'])
        for part in('approach','aim','between'):
            q=[(k.split(' | '),n) for k,n in d.items() if k.startswith(part)]; N=sum(n for _,n in q)
            if not N: continue
            sh=lambda c:100*sum(n for k,n in q if c(k[1]))/N
            dif=[(k,n) for k,n in q if k[1][0]!=k[1][1]]; D=max(sum(n for _,n in dif),1)
            ds=lambda c:100*sum(n for k,n in dif if c(k[1]))/D
            print(f"{who} plays, {part}, n {N}: same careful=solo {sh(lambda s:s[0]==s[1]):.0f}% | careful=rule {sh(lambda s:s[0]==s[2]):.0f} solo=rule {sh(lambda s:s[1]==s[2]):.0f} | careful=kiting {sh(lambda s:s[0]==s[3]):.0f} solo=kiting {sh(lambda s:s[1]==s[3]):.0f} || where they differ: solo=rule {ds(lambda s:s[1]==s[2]):.0f} careful=rule {ds(lambda s:s[0]==s[2]):.0f} careful=kiting {ds(lambda s:s[0]==s[3]):.0f}")
            if who=='careful':
                for name,i in(('careful',2),('solo-2',3),('step-back',4),('kiting',5)):
                    c=collections.Counter()
                    for k,n in q: c[k[i]]+=n
                    print('      ',name,', '.join(f'{a} {100*n/N:.0f}%' for a,n in c.most_common(5)))
                c=collections.Counter()
                for k,n in dif: c[k[2]+' -> '+k[3]]+=n
                print('       changes:',', '.join(f'{a} {100*n/N:.1f}%' for a,n in c.most_common(5)))
