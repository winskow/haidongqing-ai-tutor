import { Button, Text, View } from '@tarojs/components';
import Taro from '@tarojs/taro';
import { Component, type ErrorInfo, type PropsWithChildren, type ReactNode } from 'react';

interface State {
  error: Error | null;
  recovering: boolean;
}

export class AppErrorBoundary extends Component<PropsWithChildren, State> {
  state: State = { error: null, recovering: false };

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Unhandled miniprogram render error', error, info.componentStack);
  }

  private recover = async () => {
    this.setState({ recovering: true });
    try {
      await Taro.reLaunch({ url: '/pages/home/index' });
      this.setState({ error: null, recovering: false });
    } catch (reason) {
      console.error('Failed to recover miniprogram navigation', reason);
      this.setState({ recovering: false });
    }
  };

  render(): ReactNode {
    if (!this.state.error) return this.props.children;
    return <View className='crashPage' role='alert'>
      <View className='crashMark'><Text className='crashMarkText'>!</Text></View>
      <Text className='crashTitle'>页面暂时无法显示</Text>
      <Text className='crashCopy'>小程序已停止当前页面，避免继续产生错误。你的云端学习档案不会因此丢失，可以返回首页重新加载。</Text>
      {process.env.NODE_ENV !== 'production' ? <Text className='crashDebug'>{this.state.error.message}</Text> : null}
      <Button className='crashButton' loading={this.state.recovering} disabled={this.state.recovering} onClick={this.recover}>返回首页并重试</Button>
    </View>;
  }
}
