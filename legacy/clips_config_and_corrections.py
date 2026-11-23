import json
C=[("01","El taconcito Parte 2",[[102.05,108.9],[941.0,945.3],[2045.05,2049.8],[2063.0,2068.6],[2251.2,2253.6],[2323.2,2333.3],[2460.0,2463.0],[2515.7,2525.2],[2562.1,2566.8],[2649.1,2655.6]],
  {"hook":"PARTE 2: POR FIN LLEGAMOS AL TACÓN","blur_ranges":[[2515.0,2526.0]]}),
("02","Naufrago en GTA VI",[[6108.65,6111.8],[6438.6,6445.2],[6465.6,6471.4],[6477.7,6485.3],[6493.4,6499.7],[6506.85,6512.5],[6522.8,6526.6],[6553.1,6558.6],[6561.4,6566.0],[6640.7,6647.5],[6660.0,6663.8],[6775.7,6778.6],[6782.6,6785.4],[6931.8,6933.8],[6935.8,6940.0],[6962.2,6963.9]],
  {"hook":"SE ME HUNDIÓ LA LANCHA EN GTA VI","keep":[7,9]}),
("03","Todo sea por Lucia",[[1565.6,1571.7],[3424.7,3427.7],[3516.3,3522.0],[3580.3,3588.0],[5802.4,5803.6],[5809.3,5815.0],[5823.3,5828.0],[5921.9,5927.4],[5939.5,5944.2]],
  {"hook":"ARREGLANDO LA CASA PARA LUCÍA"}),
("04","De pobre a armado",[[2562.1,2566.8],[2731.6,2736.9],[4169.8,4172.7],[4174.6,4178.4],[4684.1,4688.6],[4748.8,4752.4],[4755.5,4761.9],[4762.7,4769.8],[4772.3,4780.0],[4790.3,4801.0]],
  {"hook":"ME QUEDÉ POBRE EN GTA VI"}),
("05","GTA VI pero en Mexico",[[2840.1,2851.7],[2880.0,2885.3],[2889.5,2891.3],[5939.4,5944.2]],{"hook":"GTA VI PERO EN MÉXICO"}),
("06","Cuando tu TikTok pega",[[266.0,270.0],[273.1,276.0],[4554.5,4565.2],[4577.0,4585.4]],{"hook":"CUANDO TU TIKTOK PEGA"}),
("07","Jason en el gym",[[1517.0,1523.4],[1528.6,1534.2],[1541.0,1547.2],[3633.2,3638.9],[3642.3,3644.0],[3663.1,3664.4],[3672.5,3674.3],[3701.5,3722.0],[3723.2,3726.0]],{"hook":"JASON EN EL GYM"}),
]
W=json.load(open('words.json'))
G={"deberás":"de veras","Amonos.":"Vámonos.","Amonos":"Vámonos","quistando":"quedé","agufrago":"náufrago","yoy,":"a Joy,","yoy?":"Joy?",
 "raid?":"ride?","raid,":"ride,","llévanme":"llévenme","pinge,":"chingues,","esperad":"Espérate,","canso":"cansó","verdemente":"verde",
 "hombros":"hombres","lucia":"Lucía","niuos":"Unidos","estados":"Estados","cambiar":"chambear","ches":"Estos","bella":"vato","meteno":"",
 "abrete":"ábrete","nale":"ándale","pego.":"pegó.","Tik":"TikTok","Tok":"","Tok.":"","tiktok":"TikTok","tiktok,":"TikTok,","seguirá":"seguiré","complete":"completé",
 "aguante.":"aguanté.","pondremos":"pondré","rape":"set","durisimo":"durísimo","Disculpame":"Discúlpame"}
P={(2046.6,"es"):"",(2047.2,"este"):"",(2048.5,"es"):"",(2048.8,"el"):"",(2049.3,"va"):"¡va,",(2049.7,"perfecto"):"perfecto!",
 (2064.2,"vamos"):"",(2065.6,"uno"):"uno,",(2065.8,"vamos"):"vamos;",(2066.0,"a"):"",(2066.1,"la"):"",(2066.2,"con"):"",(2066.4,"dos"):"dos,",(2067.6,"mujeres"):"mujeres;",
 (2327.9,"que"):"",(2328.1,"que,"):"",(2330.0,"a"):"",(2564.8,"el"):"al",(2565.5,"este,"):"",(2649.5,"llegamos"):"lleguemos",(2653.0,"este"):"",(2653.3,"el"):"",
 (6108.7,"esa"):"Esa",(6109.5,"si"):"sí",(6439.0,"es"):"",(6439.1,"fea"):"",(6439.7,"en"):"",(6440.3,"me"):"",(6440.3,"di"):"",(6440.6,"y"):"",
 (6477.8,"donde"):"¿Dónde",(6477.9,"estoy,"):"estoy?",(6481.4,"demonios"):"Demonios,",(6481.9,"donde"):"¿dónde",(6482.1,"quedé"):"quedé?",
 (6482.6,"ya"):"",(6483.1,"me"):"",(6483.2,"quedé"):"",(6483.6,"sin"):"",(6494.0,"hoy"):"",(6507.3,"es"):"le",(6547.3,"mi"):"me",(6647.1,"mi"):"me",(6663.6,"llegó."):"llego.",
 (6931.9,"hasta"):"¿Hasta",(6932.4,"cuando"):"cuándo",(1565.6,"está"):"Estaba",(5939.5,"me"):"Ya",(5939.6,"lito"):"merito,",
 (4774.6,"de"):"",(4800.7,"la"):"del",(2890.7,"a"):"",(4581.9,"un"):"en",(3643.1,"ya"):"",(3643.2,"hizo"):"",(3643.3,"un"):"",(3726.0,"lo"):"",
 (4556.6,"me"):"",(4556.8,"volví"):"",(4557.0,"a"):"",(4557.2,"ver"):"",(4557.2,"al"):"",(4557.3,"oigo."):"",(5809.4,"cambiar"):"cambiar",(4800.6,"de"):"",(274.9,"tiktok,"):"TikTok,"}
DEL=[]
def inside(t,segs): return any(a-0.05<=t<=b for a,b in segs)
allsegs=[s for c in C for s in c[2]]
fix=[]
for w in W:
    x=dict(w)
    if inside(w['s'],allsegs):
        x['w']=G.get(w['w'],w['w'])
        for (t,o),n in P.items():
            if abs(w['s']-t)<0.06 and w['w']==o: x['w']=n
        if any(a<=w['s']<=b for a,b in DEL) or not x['w']: continue
    fix.append(x)
json.dump(fix,open('words_fixed.json','w'),ensure_ascii=False)
cfg={"src":"__SRC__","mic_wav":"__MIC__","words":"__WORDS__","font":"Poppins","audio_track":0,"clips":[dict(id=c,name=n,segs=s,**o) for c,n,s,o in C]}
json.dump(cfg,open('s5_clips.json','w'),ensure_ascii=False)
for c,n,s,o in C: print(c,'|',' '.join(w['w'] for w in fix if inside(w['s'],s)))
