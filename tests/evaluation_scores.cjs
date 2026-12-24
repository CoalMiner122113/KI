const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');

const config = {model:'fixture', context:65536, effort:'default', output:16384};
const trial = {version:'1', harness:'a', artifact:{fingerprint:'b'}, config, track:'development', status:'complete'};
const report = {version:'1', harness:'a', fingerprints:{fixture:'b'}, runs:[
    {...trial,id:'1',score:97.7,human:80},
    {...trial,id:'2',score:90,human:0},
    {...trial,id:'3',score:70},
    {...trial,id:'4',score:100,status:'cancelled'},
    {...trial,id:'5',score:100,harness:'other'}
]};
const sandbox = {api:async route => route==='evaluations' ? structuredClone(report) :
    {attempts:[{score:60},{score:route==='evaluations/1'?99.67:100}]}};
vm.runInNewContext(fs.readFileSync(require.resolve('../ki/web/evaluations.js'),'utf8'),sandbox);

test('graded trials retain exact final automated values in comparisons',async()=>{
    const data=await sandbox.evaluationReport();
    const auto=sandbox.evalStats(data,config,'development',false);
    const combined=sandbox.evalStats(data,config,'development',true);
    assert.equal(auto.n,3);
    assert.equal(auto.score,(99.67+100+70)/3);
    assert.equal(combined.n,2);
    assert.equal(combined.score,(97.7+90)/2);
    assert.equal(combined.human,40);
    assert.equal(sandbox.evalStats(data,{...config,context:131072},'development',false).score,null);
    assert.equal(sandbox.automaticScore({human:100,score:0,automated:0}),0);
    assert.equal(sandbox.automaticScore({human:50,score:75}),undefined);
});

test('Benchmark 2.0 skills, pass rates and archives stay separate',()=>{
    const base={...trial,version:'ki-benchmark-2.0',score:95,skills:{testing:80},checks:{ok:true}};
    const data={...report,version:base.version,runs:[...report.runs,base,{...base,score:50},
        {...base,checks:{ok:false}},{...base,harness:'old',score:100}]};
    const v2=sandbox.evalStats(data,config,'development',false);
    assert.equal(v2.n,3);
    assert.equal(v2.skill('testing'),80);
    assert.equal(v2.reliability,100/3);
    assert.equal(sandbox.evalStats({...data,harness:'old'},config,'development',false).score,100);
    assert.equal(sandbox.evalStats(data,config,'qualification',false).reliability,null);
});

test('profile filter and retained automated score survive grading and archive view',()=>{
    const cfg={...config,sampling:'standard'};
    const data={...report,runs:[
        {...trial,config:cfg,score:76,automated:84.44,latest:38,human:0},
        {...trial,config:{...config,sampling:'penalty'},score:92},
        {...trial,score:64}]};
    const stats=mode=>sandbox.evalStats(data,cfg,'development',mode);
    assert.equal(stats(false).score,84.44);
    assert.equal(stats(false).latest,38);
    assert.equal(stats(true).score,76);
    assert.equal(sandbox.evalStats(data,{...config,sampling:'baseline'},'development',false).score,64);
});

test('latest measured settings keep different effort and output budgets and include zero',()=>{
    const cfg={...config,context:131072,output:32768,sampling:'standard',effort:'high'};
    const saved={...trial,config:cfg,ended:20,score:90,human:87,automated:77.78};
    const data={...report,runs:[
        {...trial,ended:10,score:62},
        {...saved,config:{...cfg,model:'coder',effort:'default'},ended:22,score:0,human:null},
        saved,
        {...saved,ended:30,track:'qualification'},
        {...saved,ended:33,harness:'old'},
        {...saved,ended:35,artifact:{fingerprint:'obsolete'}},
        {...saved,ended:36,status:'failed'},
        {...saved,ended:40,version:'old'},
    ],fingerprints:{fixture:'b',coder:'b'}};
    const runs=sandbox.evalRecent(data,'development',false);
    assert.deepEqual(runs.map(r=>r.ended),[22,20,10]);
    assert.equal(sandbox.evalSettings(runs[0]).effort,'default');
    assert.equal(sandbox.evalSettings(runs[2]).sampling,'baseline');
    assert.equal(sandbox.evalStats(data,sandbox.evalSettings(runs[1]),'development',false).score,77.78);
    assert.equal(sandbox.evalRecent(data,'development',true).length,1);
    assert.equal(sandbox.evalStats(data,{...cfg,output:16384},'development',false).score,null);
    assert.equal(data.runs[0].ended,10);
});

test('benchmark buttons keep active and archived trial counts distinct',()=>{
    const choices=sandbox.evaluationCohorts({...report,suites:{'1':{},'2':{}},runs:[
        {...trial,ended:12},{...trial,ended:15},{...trial,status:'running'},
        {...trial,harness:'archive',ended:3},{...trial,harness:'cancelled',status:'cancelled'}
    ]});
    assert.equal(choices.length,3);
    assert.equal(choices[0].count,2);
    assert.equal(choices[0].last,15);
    assert.equal(choices[1].count,0);
    assert.equal(choices[2].archive,true);
    assert.equal(choices[2].count,1);
});

test('model search handles punctuation and distinguishes runtime and quantization',()=>{
    const id='unsloth-deepseek-v4-flash-0731-ud-iq3_xxs';
    const {name,variant}=sandbox.evaluationModelLabel(id);
    assert.equal(name,'DeepSeek V4 Flash 0731');
    assert.equal(variant,'UD-IQ3_XXS');
    assert.equal(sandbox.evaluationModelLabel('unsloth-deepseek-v4-1-flash-1214-ud-iq3_xxs').name,'DeepSeek V4.1 Flash 1214');
    assert.equal(sandbox.evaluationModelLabel('qwen38-flash-next-3bit').name,'Qwen3.8 Flash Next');
    assert.equal(sandbox.evaluationModelLabel('qwen4-35b-a3b-q4_k_m').variant,'Q4_K_M');
    assert.ok(sandbox.evaluationSearch('unsloth flash iq3',id));
    assert.ok(sandbox.evaluationSearch('Qwen3.8','qwen38-flash-next'));
    assert.ok(!sandbox.evaluationSearch('omlx',id));
});
