import test from 'node:test';
import assert from 'node:assert/strict';
import { Object3D, AnimationMixer, AnimationClip, NumberKeyframeTrack } from '../public/static/vendor/three/build/three.module.js';
import { SignPlayer } from '../public/static/js/player.js';

function setup() {
  const root = new Object3D();
  const mixer = new AnimationMixer(root);
  const clips = ['SIGN_AO','SIGN_DUNG','SIGN_CAI_BAT'].map((name) => new AnimationClip(
    name, 1, [new NumberKeyframeTrack('.position[x]',[0,0.5,1],[0,1,0])],
  ));
  const changes=[];
  const player=new SignPlayer(mixer,clips,(state)=>changes.push(state));
  const entry=(clip)=>({input:clip,gloss:clip.slice(5),clip});
  const advance=(seconds)=>{for(let i=0;i<Math.round(seconds*100);i++)mixer.update(0.01);};
  return {root,mixer,player,changes,entry,advance};
}

test('the real mixer completes an ordered sequence exactly once',()=>{
  const {player,entry,advance,changes}=setup();
  player.playSequence([entry('SIGN_AO'),entry('SIGN_DUNG')]);
  advance(1.05);
  assert.equal(player.index,1);
  assert.equal(player.state,'playing');
  advance(1.1);
  assert.equal(player.state,'finished');
  assert.equal(player.getProgress().fraction,1);
  advance(2);
  assert.equal(changes.filter(s=>s.state==='finished').length,1);
});

test('pause freezes the timeline and changing speed does not resume it',()=>{
  const {player,entry,advance}=setup();
  player.playSequence([entry('SIGN_AO')]);
  advance(.2);
  player.pause();
  const before=player.getProgress().elapsed;
  player.setSpeed(1.5);
  advance(.5);
  assert.equal(player.getProgress().elapsed,before);
  player.resume();
  advance(.2);
  assert.ok(Math.abs(player.getProgress().elapsed-before-.3)<.0001);
});

test('a new sequence replaces pending clips from the old request',()=>{
  const {player,entry,advance,changes}=setup();
  player.playSequence([entry('SIGN_AO'),entry('SIGN_DUNG')]);
  advance(.3);
  player.playSequence([entry('SIGN_CAI_BAT')]);
  advance(1.2);
  assert.equal(player.state,'finished');
  assert.equal(player.queue.length,1);
  assert.ok(!changes.some(s=>s.current?.clip==='SIGN_DUNG'));
});

test('stop restores neutral and cannot restart a canceled queue',()=>{
  const {root,player,entry,advance}=setup();
  player.playSequence([entry('SIGN_AO'),entry('SIGN_DUNG')]);
  advance(.5);
  assert.ok(root.position.x>.9);
  player.stop();
  advance(2);
  assert.equal(player.state,'idle');
  assert.equal(player.queue.length,0);
  assert.equal(root.position.x,0);
});

test('the same animation can appear twice consecutively',()=>{
  const {player,entry,advance}=setup();
  player.playSequence([entry('SIGN_AO'),entry('SIGN_AO')]);
  advance(1.1);
  assert.equal(player.index,1);
  assert.equal(player.state,'playing');
  advance(1.1);
  assert.equal(player.state,'finished');
});

test('missing clips and empty plans are rejected',()=>{
  const {player,entry}=setup();
  assert.throws(()=>player.playSequence([entry('SIGN_MISSING')]));
  assert.throws(()=>player.playSequence([]));
  assert.equal(player.state,'idle');
});
