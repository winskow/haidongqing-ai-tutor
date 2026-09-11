export default defineAppConfig({
  pages: ['pages/home/index', 'pages/admissions/index', 'pages/onboarding/index', 'pages/legal-consent/index', 'pages/account/index', 'pages/account-link/index', 'pages/exam/index', 'pages/goal/index', 'pages/task/index', 'pages/review/index', 'pages/memory/index', 'pages/tutor/index'],
  window: {
    navigationBarTitleText: '海冬青升学 AI',
    navigationBarBackgroundColor: '#F5F8F4',
    navigationBarTextStyle: 'black',
    backgroundColor: '#F5F8F4',
  },
  tabBar: {
    color: '#66756C',
    selectedColor: '#176B4D',
    backgroundColor: '#FFFFFF',
    list: [
      { pagePath: 'pages/home/index', text: '学习' },
      { pagePath: 'pages/admissions/index', text: '升学' },
      { pagePath: 'pages/tutor/index', text: 'Tutor' },
    ],
  },
});
