import React from 'react';
import {Composition, registerRoot} from 'remotion';
import {Film} from './Film';
import TL from './timeline.generated.json';

const Root = () => (
  <Composition id="Film" component={Film} durationInFrames={TL.durationFrames} fps={TL.fps} width={TL.width} height={TL.height} />
);
registerRoot(Root);
