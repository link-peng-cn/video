import {Composition} from 'remotion';
import {Title, defaults} from './Title';

export const RemotionRoot = () => (
  <Composition id="Title" component={Title} defaultProps={defaults}
    width={1920} height={1080} fps={25} durationInFrames={50}
    calculateMetadata={({props: {sequence, graphic}}) => ({
      width: sequence.width, height: sequence.height,
      fps: sequence.fps[0] / sequence.fps[1], durationInFrames: graphic.len_f,
    })} />
);
